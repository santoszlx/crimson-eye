"""Olho vermelho guiado pela palma da mao, com a webcam espelhada."""

import argparse
import logging
import os
import sys
import time

# no windows o Media Foundation as vezes passa mais de um minuto negociando
# transformacao de hardware com a webcam. com isso desligado ela abre na hora
if sys.platform == "win32":
    os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("GLOG_minloglevel", "2")       # cala a boca do mediapipe no terminal
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame

import config as cfg
from efeitos import MoreiraEfeitos
from olho import MoreiraOlho
from painel import MoreiraPainel
from rastreio import Leitura, MoreiraCam, MoreiraRastreio

log = logging.getLogger("hand_signal")
OLHO_W = cfg.LARG - cfg.PAINEL


def dpi():
    # senao o windows amplia a janela com escala de 125%
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def abrir_janela(fps_max):
    # com SCALED da pra redimensionar e usar F11 sem cuidar de escala,
    # e o vsync segue o monitor sem tearing
    flags = pygame.SCALED | pygame.RESIZABLE
    if fps_max == 0:
        try:
            return pygame.display.set_mode((cfg.LARG, cfg.ALT), flags, vsync=1), True
        except pygame.error:
            log.info("vsync nao rolou, usando limite de fps")
    return pygame.display.set_mode((cfg.LARG, cfg.ALT), flags), False


def alvo_do_mouse():
    # sem webcam o mouse vira o alvo, util pra testar o visual
    if not pygame.mouse.get_focused():
        return None
    mx, my = pygame.mouse.get_pos()
    if mx >= OLHO_W:
        return None
    return ((mx - OLHO_W / 2) / (OLHO_W / 2) * 1.1, (my - cfg.ALT / 2) / (cfg.ALT / 2) * 1.1)


def prever(leitura, agora):
    # o rastreio vem a 16-30 quadros por segundo e a janela desenha bem mais.
    # no intervalo o olho segue na direcao que a mao ia, e isso ainda
    # compensa o atraso do modelo
    if leitura.alvo is None:
        return None
    dt = min(max(agora - leitura.t_quadro, 0.0), cfg.PREVISAO_MAX)
    x = leitura.alvo[0] + leitura.vel[0] * dt
    y = leitura.alvo[1] + leitura.vel[1] * dt
    return max(-1.2, min(1.2, x)), max(-1.2, min(1.2, y))


def nivel_status(status, tem_alvo, modo_mouse):
    if modo_mouse:
        return "mouse"
    if tem_alvo:
        return "ok"
    return "quase" if status == "Move palm into box" else "nada"


def main():
    ap = argparse.ArgumentParser(description="olho vermelho controlado pela mao na webcam")
    ap.add_argument("--cam", type=int, default=cfg.CAM_INDICE, help="indice da webcam (0, 1, 2...)")
    ap.add_argument("--mouse", action="store_true", help="nem abre a camera, o olho segue o mouse")
    ap.add_argument("--fps", type=int, default=cfg.FPS_MAX, help="limite de fps (0 = acompanha o monitor)")
    ap.add_argument("--rapido", action="store_true", help="ja comeca com a exposicao rapida (30 fps, precisa de luz)")
    ap.add_argument("--shot", help="salva um print depois de uns segundos e fecha")
    ap.add_argument("--shot-depois", type=float, default=3.0, help="quantos segundos espera pro --shot")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    dpi()
    pygame.init()
    tela, vsync = abrir_janela(args.fps)
    pygame.display.set_caption("Hand Signal")

    moreira = MoreiraOlho(OLHO_W, cfg.ALT)
    quadro = moreira.nova_surface()
    efeitos = MoreiraEfeitos(quadro, moreira.paleta)
    painel = MoreiraPainel(OLHO_W, cfg.PAINEL, cfg.ALT)

    moreira_cam = moreira_rastreio = None
    if not args.mouse:
        moreira_cam = MoreiraCam(args.cam)
        moreira_cam.exposicao_rapida = args.rapido
        moreira_rastreio = MoreiraRastreio(moreira_cam)
        moreira_cam.start()
        moreira_rastreio.start()

    relogio = pygame.time.Clock()
    limite = args.fps if args.fps > 0 else (0 if vsync else 144)
    t0 = antes = time.perf_counter()
    fps_render = 60.0
    ultimo_alvo, t_alvo = None, -10.0
    tinha_alvo = False
    ult_piscadas = ult_letras = 0
    quadros = 0
    rodando = True
    while rodando:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                rodando = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    rodando = False
                elif ev.key == pygame.K_SPACE:
                    moreira.piscar()
                elif ev.key == pygame.K_g:
                    moreira.dar_glitch(1.0)
                elif ev.key == pygame.K_m:
                    moreira.trocar_letra()
                elif ev.key == pygame.K_e and moreira_cam:
                    moreira_cam.alternar_exposicao()
                elif ev.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()

        agora = time.perf_counter()
        dt = min(0.05, agora - antes)
        antes = agora
        t = agora - t0
        if dt > 0:
            fps_render += (1.0 / dt - fps_render) * 0.05

        leitura = moreira_rastreio.pegar() if moreira_rastreio else Leitura(sem_camera=True)
        modo_mouse = leitura.sem_camera
        if modo_mouse:
            moreira_alvo = alvo_do_mouse()
            status = "Following mouse" if moreira_alvo else "No camera"
        else:
            moreira_alvo = prever(leitura, agora)
            status = leitura.status

        if moreira_alvo is not None:
            ultimo_alvo, t_alvo = moreira_alvo, t
        elif t - t_alvo < cfg.SEGURA_ALVO:
            moreira_alvo = ultimo_alvo          # mao sumiu rapidinho, mantem o olhar
        if (moreira_alvo is not None) != tinha_alvo:
            moreira.dar_glitch(0.7, 0.25)       # achou ou perdeu a mao: tremidinha
            tinha_alvo = moreira_alvo is not None

        # gestos: uma mao fechando pisca, as duas juntas trocam a letra da pupila
        if leitura.piscadas > ult_piscadas:
            moreira.piscar()
        if leitura.letras > ult_letras:
            moreira.trocar_letra()
        ult_piscadas, ult_letras = leitura.piscadas, leitura.letras

        moreira.olhar_para(moreira_alvo)
        moreira.atualizar(t, dt)
        moreira.desenhar(t, quadro)
        efeitos.compor(tela, moreira.glitch)
        efeitos.brilho(tela)
        painel.atualizar(t, leitura, status, nivel_status(status, moreira_alvo is not None, modo_mouse),
                         moreira.mira, moreira.letra, fps_render, modo_mouse)
        painel.desenhar(tela)
        pygame.display.flip()

        quadros += 1
        if args.shot and t >= args.shot_depois:
            pygame.image.save(tela, args.shot)
            rodando = False
        relogio.tick(limite)

    log.info("fechando: %.0f fps de media em %.0f s", quadros / max(t, 1e-3), t)
    if moreira_rastreio:
        moreira_rastreio.rodando = moreira_cam.rodando = False
        moreira_rastreio.join(timeout=1.0)
        moreira_cam.join(timeout=1.0)
    pygame.quit()


if __name__ == "__main__":
    main()
