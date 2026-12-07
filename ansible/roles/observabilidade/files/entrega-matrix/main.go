// Entrega do relatório do investigador numa sala cifrada do Matrix (ADR 0047).
//
// Recebe Markdown por HTTP, na rede interna do compose, e posta na sala como
// m.notice cifrado. O investigador não sabe nada de Matrix: trocar a entrega
// não mexe nele.
//
// Subcomandos (dentro do container):
//
//	entrega-matrix servir     a entrega (padrão)
//	entrega-matrix preparar   cria as chaves de cross-signing do bot e
//	                          imprime a chave de recuperação, uma vez só
//	entrega-matrix saude      consulta /saude do serviço e sai com 0 ou 1
//	entrega-matrix enviar     lê Markdown da entrada e posta na sala
//
// Configuração por ambiente: MATRIX_SERVIDOR, MATRIX_USUARIO, MATRIX_SALA,
// PORTA e DADOS. Segredos em arquivo, em SEGREDOS: senha (do bot),
// chave-recuperacao e chave-picle (cifra o armazém de chaves em disco).
//
// Nada do relatório vai para o log: os logs do LXC chegam ao Loki, e a
// investigação seguinte leria o que o relatório citasse.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/rs/zerolog"
	"maunium.net/go/mautrix"
	"maunium.net/go/mautrix/crypto/cryptohelper"
	"maunium.net/go/mautrix/event"
	"maunium.net/go/mautrix/format"
	"maunium.net/go/mautrix/id"
)

// Markdown maior que isto é recusado já na entrada. O do lab tinha uns 4 KiB.
const limiteCorpo = 32 * 1024

// O limite que vale é o do evento: 64 KiB no Matrix, já com o HTML gerado do
// Markdown, cifrado e em base64 dentro do JSON (uns 2,7x o Markdown). A
// entrega mede o evento cifrado e recusa antes de enviar, com folga para o
// envelope que o servidor acrescenta.
const limiteEvento = 60 * 1024

var errGrandeDemais = errors.New("relatório grande demais para um evento do Matrix")

type config struct {
	servidor string
	usuario  id.UserID
	sala     id.RoomID
	porta    string
	dados    string
	segredos string
}

func lerConfig() config {
	return config{
		servidor: ambiente("MATRIX_SERVIDOR", "https://matrix-client.matrix.org"),
		usuario:  id.UserID(ambiente("MATRIX_USUARIO", "")),
		sala:     id.RoomID(ambiente("MATRIX_SALA", "")),
		porta:    ambiente("PORTA", "8080"),
		dados:    ambiente("DADOS", "/dados"),
		segredos: ambiente("SEGREDOS", "/run/segredos"),
	}
}

func ambiente(nome, padrao string) string {
	if v := os.Getenv(nome); v != "" {
		return v
	}
	return padrao
}

func (c config) segredo(nome string) (string, error) {
	b, err := os.ReadFile(filepath.Join(c.segredos, nome))
	if err != nil {
		return "", fmt.Errorf("segredo %s: %w", nome, err)
	}
	return strings.TrimSpace(string(b)), nil
}

func main() {
	log := zerolog.New(os.Stderr).With().Timestamp().Logger().Level(zerolog.InfoLevel)
	sub := "servir"
	if len(os.Args) > 1 {
		sub = os.Args[1]
	}
	cfg := lerConfig()
	var err error
	switch sub {
	case "servir":
		err = servir(cfg, log)
	case "preparar":
		err = preparar(cfg, log)
	case "saude":
		err = saude(cfg)
	case "enviar":
		err = enviarDaEntrada(cfg)
	default:
		err = fmt.Errorf("subcomando desconhecido: %s", sub)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "erro:", err)
		os.Exit(1)
	}
}

// conectar faz o login com senha, reaproveitando o aparelho guardado no
// armazém, e carrega as chaves. Nenhum token fica salvo fora do armazém.
func conectar(ctx context.Context, cfg config, log zerolog.Logger) (*mautrix.Client, *cryptohelper.CryptoHelper, error) {
	if cfg.usuario == "" || cfg.sala == "" {
		return nil, nil, errors.New("MATRIX_USUARIO e MATRIX_SALA são obrigatórios")
	}
	senha, err := cfg.segredo("senha")
	if err != nil {
		return nil, nil, err
	}
	picle, err := cfg.segredo("chave-picle")
	if err != nil {
		return nil, nil, err
	}
	cli, err := mautrix.NewClient(cfg.servidor, "", "")
	if err != nil {
		return nil, nil, err
	}
	// O log do cliente fica em aviso: no nível de depuração ele registra
	// corpo de requisição.
	cli.Log = log.Level(zerolog.WarnLevel)
	ajudante, err := cryptohelper.NewCryptoHelper(cli, []byte(picle), filepath.Join(cfg.dados, "cripto.db"))
	if err != nil {
		return nil, nil, err
	}
	ajudante.LoginAs = &mautrix.ReqLogin{
		Type:                     mautrix.AuthTypePassword,
		Identifier:               mautrix.UserIdentifier{Type: mautrix.IdentifierTypeUser, User: cfg.usuario.String()},
		Password:                 senha,
		InitialDeviceDisplayName: "entrega-matrix (observabilidade)",
	}
	if err = ajudante.Init(ctx); err != nil {
		return nil, nil, fmt.Errorf("login e armazém de chaves: %w", err)
	}
	// Chave de sala só para aparelho assinado pelo próprio dono (cross-signing).
	// O padrão do mautrix-go manda para qualquer aparelho listado na conta.
	ajudante.Machine().SendKeysMinTrust = id.TrustStateCrossSignedTOFU
	cli.Crypto = ajudante
	return cli, ajudante, nil
}

// preparar cria as chaves de cross-signing e a chave de recuperação do bot.
// Roda uma vez, à mão, pelo entrega-matrix-preparar.sh, com o log do Docker
// desligado: a chave sai só no terminal (docs/observabilidade.md).
func preparar(cfg config, log zerolog.Logger) error {
	ctx := context.Background()
	cli, ajudante, err := conectar(ctx, cfg, log)
	if err != nil {
		return err
	}
	defer ajudante.Close()
	// O preparar roda com o armazém em tmpfs: o aparelho dele não volta.
	// Sair o apaga da conta, em qualquer saída depois do conectar, até numa
	// recusa; o servir cria o seu e o assina com a chave. Uma falha dentro do
	// conectar, depois do login, ainda deixa o aparelho (apague no Element).
	defer func() {
		if _, err := cli.Logout(ctx); err != nil {
			fmt.Fprintln(os.Stderr, "aviso: o aparelho do preparar ficou na conta; apague-o no Element:", err)
		}
	}()
	mach := ajudante.Machine()
	temChaves, _, err := mach.GetOwnVerificationStatus(ctx)
	if err != nil {
		return err
	}
	if temChaves {
		// O Element cria as chaves no cadastro da conta. A chave de
		// recuperação, então, vem dele (docs/observabilidade.md, passo 5).
		return errors.New("o bot já tem chaves de cross-signing: use a chave de recuperação do Element, ou redefina a identidade nele")
	}
	senha, err := cfg.segredo("senha")
	if err != nil {
		return err
	}
	chave, _, err := mach.GenerateAndUploadCrossSigningKeysWithPassword(ctx, senha, "")
	if err != nil {
		return err
	}
	// Logo depois de gerar: com as chaves já no servidor, uma falha nas
	// assinaturas abaixo perderia a chave, e o preparar recusaria para sempre.
	// A assinatura que faltar, o servir refaz com a chave.
	fmt.Println(chave)
	if err = mach.SignOwnDevice(ctx, mach.OwnIdentity()); err != nil {
		return err
	}
	return mach.SignOwnMasterKey(ctx)
}

// estado guarda por que a entrega não está pronta. Vazio é pronta.
type estado struct {
	mu     sync.Mutex
	motivo string
}

func (e *estado) definir(motivo string) {
	e.mu.Lock()
	defer e.mu.Unlock()
	e.motivo = motivo
}

func (e *estado) ler() string {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.motivo
}

func servir(cfg config, log zerolog.Logger) error {
	ctx, parar := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer parar()

	cli, ajudante, err := conectar(ctx, cfg, log)
	if err != nil {
		return err
	}
	defer ajudante.Close()
	if err = confiarNoProprioAparelho(ctx, cfg, ajudante); err != nil {
		return err
	}

	est := &estado{motivo: "sem a primeira sincronização"}
	sincronizado := make(chan struct{})
	var umaVez sync.Once
	sincronizador := cli.Syncer.(*mautrix.DefaultSyncer)
	sincronizador.OnSync(func(context.Context, *mautrix.RespSync, string) bool {
		umaVez.Do(func() { close(sincronizado) })
		return true
	})
	// Convite para a sala configurada é aceito; para outra sala, ignorado.
	sincronizador.OnEventType(event.StateMember, func(ctx context.Context, evt *event.Event) {
		if evt.RoomID != cfg.sala || evt.GetStateKey() != cfg.usuario.String() ||
			evt.Content.AsMember().Membership != event.MembershipInvite {
			return
		}
		if _, err := cli.JoinRoomByID(ctx, cfg.sala); err != nil {
			log.Error().Err(err).Msg("convite da sala recusado pelo servidor")
		} else {
			log.Info().Msg("entrou na sala")
		}
	})

	go func() {
		for ctx.Err() == nil {
			if err := cli.SyncWithContext(ctx); err != nil && !errors.Is(err, context.Canceled) {
				log.Error().Err(err).Msg("sincronização parou; tentando de novo em 30 s")
				est.definir("sincronização parada")
				select {
				case <-time.After(30 * time.Second):
				case <-ctx.Done():
				}
			}
		}
	}()

	// A conferência da sala roda depois de cada sincronização bem-sucedida,
	// no máximo a cada 30 s: a sala pode mudar (cifra desligada não existe,
	// mas regra de entrada e histórico podem).
	go func() {
		select {
		case <-sincronizado:
		case <-ctx.Done():
			return
		}
		for {
			anterior := est.ler()
			atual := conferirSala(ctx, cfg, cli)
			est.definir(atual)
			if atual != anterior {
				if atual == "" {
					log.Info().Msg("pronta para entregar")
				} else {
					log.Warn().Str("motivo", atual).Msg("entrega suspensa")
				}
			}
			select {
			case <-time.After(30 * time.Second):
			case <-ctx.Done():
				return
			}
		}
	}()

	mux := http.NewServeMux()
	mux.HandleFunc("GET /saude", func(w http.ResponseWriter, r *http.Request) {
		if motivo := est.ler(); motivo != "" {
			responder(w, http.StatusServiceUnavailable, map[string]string{"estado": "suspensa", "motivo": motivo})
			return
		}
		responder(w, http.StatusOK, map[string]string{"estado": "pronta"})
	})
	mux.HandleFunc("POST /enviar", func(w http.ResponseWriter, r *http.Request) {
		if motivo := est.ler(); motivo != "" {
			responder(w, http.StatusServiceUnavailable, map[string]string{"erro": motivo})
			return
		}
		var pedido struct {
			Markdown string `json:"markdown"`
		}
		corpo := http.MaxBytesReader(w, r.Body, limiteCorpo)
		if err := json.NewDecoder(corpo).Decode(&pedido); err != nil || strings.TrimSpace(pedido.Markdown) == "" {
			responder(w, http.StatusBadRequest, map[string]string{"erro": "esperado {\"markdown\": \"...\"} até 32 KiB"})
			return
		}
		eventoID, err := enviarCifrado(r.Context(), cfg, cli, ajudante, pedido.Markdown)
		if errors.Is(err, errGrandeDemais) {
			log.Warn().Int("bytes", len(pedido.Markdown)).Msg("relatório recusado: grande demais")
			responder(w, http.StatusRequestEntityTooLarge, map[string]string{"erro": err.Error()})
			return
		}
		if err != nil {
			// O erro do mautrix-go não leva o conteúdo; o tamanho ajuda a
			// separar relatório grande demais de servidor fora.
			log.Error().Err(err).Int("bytes", len(pedido.Markdown)).Msg("envio falhou")
			responder(w, http.StatusBadGateway, map[string]string{"erro": err.Error()})
			return
		}
		log.Info().Str("evento", eventoID.String()).Int("bytes", len(pedido.Markdown)).Msg("relatório entregue")
		responder(w, http.StatusOK, map[string]string{"evento": eventoID.String()})
	})

	srv := &http.Server{Addr: ":" + cfg.porta, Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	go func() {
		<-ctx.Done()
		desligar, cancelar := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancelar()
		_ = srv.Shutdown(desligar)
	}()
	log.Info().Str("porta", cfg.porta).Msg("ouvindo")
	if err = srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return nil
}

// confiarNoProprioAparelho assina o aparelho com a chave de recuperação
// quando ele ainda não está assinado: o primeiro início depois do preparar,
// ou um armazém perdido, que vira aparelho novo (ADR 0047).
func confiarNoProprioAparelho(ctx context.Context, cfg config, ajudante *cryptohelper.CryptoHelper) error {
	mach := ajudante.Machine()
	temChaves, assinado, err := mach.GetOwnVerificationStatus(ctx)
	if err != nil {
		return fmt.Errorf("estado do cross-signing: %w", err)
	}
	if !temChaves {
		return errors.New("o bot não tem chaves de cross-signing: rode o preparar (docs/observabilidade.md)")
	}
	if assinado {
		return nil
	}
	chave, err := cfg.segredo("chave-recuperacao")
	if err != nil {
		return err
	}
	if err = mach.VerifyWithRecoveryKey(ctx, chave); err != nil {
		return fmt.Errorf("assinar o aparelho com a chave de recuperação: %w", err)
	}
	return nil
}

// conferirSala devolve por que a sala não serve, ou vazio. A cifra é
// conferida no servidor e no estado local, porque é o local que o envio usa.
func conferirSala(ctx context.Context, cfg config, cli *mautrix.Client) string {
	var membro event.MemberEventContent
	if err := cli.StateEvent(ctx, cfg.sala, event.StateMember, cfg.usuario.String(), &membro); err != nil {
		return "sem acesso à sala (convite pendente?): " + resumo(err)
	}
	if membro.Membership != event.MembershipJoin {
		return "o bot não está na sala: " + string(membro.Membership)
	}
	var cifra event.EncryptionEventContent
	if err := cli.StateEvent(ctx, cfg.sala, event.StateEncryption, "", &cifra); err != nil {
		return "sala sem cifra"
	}
	if local, err := cli.StateStore.IsEncrypted(ctx, cfg.sala); err != nil || !local {
		return "cifra da sala ainda fora do estado local"
	}
	var entrada event.JoinRulesEventContent
	if err := cli.StateEvent(ctx, cfg.sala, event.StateJoinRules, "", &entrada); err == nil &&
		entrada.JoinRule == event.JoinRulePublic {
		return "sala pública"
	}
	var historico event.HistoryVisibilityEventContent
	if err := cli.StateEvent(ctx, cfg.sala, event.StateHistoryVisibility, "", &historico); err == nil &&
		historico.HistoryVisibility == event.HistoryVisibilityWorldReadable {
		return "histórico da sala legível por qualquer um"
	}
	return ""
}

// enviarCifrado cifra explicitamente: o SendMessageEvent do mautrix-go manda
// em claro quando o estado local não diz que a sala é cifrada.
func enviarCifrado(ctx context.Context, cfg config, cli *mautrix.Client, ajudante *cryptohelper.CryptoHelper, markdown string) (id.EventID, error) {
	// Markdown sim, HTML cru não: o relatório cita log, e log é texto de fora.
	conteudo := format.RenderMarkdown(markdown, true, false)
	conteudo.MsgType = event.MsgNotice
	cifrado, err := ajudante.Encrypt(ctx, cfg.sala, event.EventMessage, &conteudo)
	if err != nil {
		return "", fmt.Errorf("cifrar: %w", err)
	}
	if bruto, err := json.Marshal(cifrado); err != nil {
		return "", fmt.Errorf("medir: %w", err)
	} else if len(bruto) > limiteEvento {
		return "", errGrandeDemais
	}
	resp, err := cli.SendMessageEvent(ctx, cfg.sala, event.EventEncrypted, cifrado, mautrix.ReqSendEvent{DontEncrypt: true})
	if err != nil {
		return "", fmt.Errorf("enviar: %w", err)
	}
	return resp.EventID, nil
}

func resumo(err error) string {
	var httpErr mautrix.HTTPError
	if errors.As(err, &httpErr) && httpErr.RespError != nil {
		return httpErr.RespError.ErrCode
	}
	return err.Error()
}

func responder(w http.ResponseWriter, status int, corpo any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(corpo)
}

func saude(cfg config) error {
	cli := http.Client{Timeout: 5 * time.Second}
	resp, err := cli.Get("http://127.0.0.1:" + cfg.porta + "/saude")
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	corpo, _ := io.ReadAll(io.LimitReader(resp.Body, 4096))
	fmt.Print(string(corpo))
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("status %d", resp.StatusCode)
	}
	return nil
}

func enviarDaEntrada(cfg config) error {
	markdown, err := io.ReadAll(io.LimitReader(os.Stdin, limiteCorpo+1))
	if err != nil {
		return err
	}
	pedido, _ := json.Marshal(map[string]string{"markdown": string(markdown)})
	cli := http.Client{Timeout: 60 * time.Second}
	resp, err := cli.Post("http://127.0.0.1:"+cfg.porta+"/enviar", "application/json", bytes.NewReader(pedido))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	corpo, _ := io.ReadAll(io.LimitReader(resp.Body, 4096))
	fmt.Print(string(corpo))
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("status %d", resp.StatusCode)
	}
	return nil
}
