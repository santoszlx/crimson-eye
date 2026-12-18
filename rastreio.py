# camera e mediapipe
# uma thread so pega quadro da webcam e guarda o ultimo, outra roda o
# mediapipe em cima dele. desse jeito nunca sobra quadro velho na fila
# e o olho reage bem mais rapido

import logging
import math
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

import config as cfg

log = logging.getLogger("hand_signal")

PALM = (0, 5, 9, 13, 17)           # pulso e as juntas da base dos dedos
HAND_LINES = (
    (0, 1, 2, 3, 4),
    (0, 5, 6, 7, 8),
    (5, 9, 10, 11, 12),
    (9, 13, 14, 15, 16),
    (13, 17, 18, 19, 20),
    (0, 17),
)
PREV_W = cfg.PAINEL - 40
PREV_H = round(PREV_W * cfg.CAM_H / cfg.CAM_W)

VERMELHO = (232, 36, 52)
BRANCO = (236, 232, 232)


@dataclass
class Leitura:
    status: str = "Starting camera"
    sem_camera: bool = False
    preview: object = None         # imagem rgb do tamanho do preview, ja pronta
    palma: tuple = None            # posicao em porcentagem
    alvo: tuple = None             # de -1 a 1 na caixa, depois do filtro
    vel: tuple = (0.0, 0.0)        # quanto o alvo anda por segundo, usado na previsao
    t_quadro: float = 0.0          # hora da captura, em perf_counter
    maos: tuple = ()               # pares (lado, fechada), um por mao
    gesto: str = "--"
    landmarks: int = 0
    fps: float = 0.0
    modelo_ms: float = 0.0
    latencia_ms: float = 0.0
    exposicao_rapida: bool = False
    piscadas: int = 0              # esses dois so crescem. a janela guarda o ultimo
    letras: int = 0                # valor lido e nenhum gesto se perde


class FiltroEuro:
    # filtro one euro: com a mao parada segura a tremedeira, e quando ela
    # acelera o corte sobe junto, entao quase nao fica atrasado
    def __init__(self, min_corte, beta, d_corte):
        self.min_corte, self.beta, self.d_corte = min_corte, beta, d_corte
        self.reset()

    def reset(self):
        self.x = self.dx = self.t = None

    @staticmethod
    def _alfa(corte, dt):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * corte * dt))

    def __call__(self, x, t):
        x = np.asarray(x, float)
        if self.x is None:
            self.x, self.dx, self.t = x, np.zeros_like(x), t
            return self.x, self.dx
        dt = max(t - self.t, 1e-3)
        self.t = t
        self.dx = self.dx + self._alfa(self.d_corte, dt) * ((x - self.x) / dt - self.dx)
        corte = self.min_corte + self.beta * float(np.linalg.norm(self.dx))
        self.x = self.x + self._alfa(corte, dt) * (x - self.x)
        return self.x, self.dx


def abertura_mao(pts):
    # media da distancia ponta do dedo -> pulso, dividida pelo tamanho da palma.
    # aberta fica la pelos 1.8, fechada perto de 1
    pulso = np.array(pts[0])
    palma = np.linalg.norm(np.array(pts[9]) - pulso) + 1e-6
    pontas = np.array([pts[i] for i in (8, 12, 16, 20)])
    return float(np.linalg.norm(pontas - pulso, axis=1).mean() / palma)


def ler_mao(landmarks, moreira_box):
    left, top, right, bottom = moreira_box
    moreira_alvo = None
    moreira_palma = None
    status = "Waiting for hand"
    if landmarks is not None:
        px, py = np.mean([landmarks[i] for i in PALM], axis=0)
        moreira_palma = (px, py)
        status = "Move palm into box"
        if left <= px <= right and top <= py <= bottom:
            moreira_alvo = (2 * (px - left) / (right - left) - 1,
                            2 * (py - top) / (bottom - top) - 1)
            status = "Tracking palm"
    return moreira_palma, moreira_alvo, status


def montar_preview(frame, moreira_maos, moreira_box, moreira_palma):
    # moreira_maos e uma lista de (landmarks, fechada)
    # o frame vem clareado; aqui escurece o fundo pra mao aparecer bem branca
    cinza = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (PREV_W, PREV_H), interpolation=cv2.INTER_AREA)
    cinza = ((cinza / 255.0) ** 1.6 * 255).astype(np.uint8)
    prev = cv2.cvtColor(cinza, cv2.COLOR_GRAY2RGB)
    sx, sy = PREV_W / frame.shape[1], PREV_H / frame.shape[0]

    # contorno fino e cantos reforcados, estilo mira de camera
    l, t, r, b = (int(moreira_box[0] * sx), int(moreira_box[1] * sy),
                  int(moreira_box[2] * sx), int(moreira_box[3] * sy))
    cv2.rectangle(prev, (l, t), (r, b), (120, 116, 118), 1)
    c = 10
    for x, y, dx, dy in ((l, t, 1, 1), (r, t, -1, 1), (l, b, 1, -1), (r, b, -1, -1)):
        cv2.line(prev, (x, y), (x + c * dx, y), BRANCO, 2)
        cv2.line(prev, (x, y), (x, y + c * dy), BRANCO, 2)

    for landmarks, fechada in moreira_maos:
        points = np.array([(x * sx, y * sy) for x, y in landmarks], np.int32)
        cor = VERMELHO if fechada else (215, 212, 212)     # mao fechada pinta de vermelho
        for chain in HAND_LINES:
            cv2.polylines(prev, [points[list(chain)]], False, cor, 1, cv2.LINE_AA)
    if moreira_palma is not None:
        px, py = int(moreira_palma[0] * sx), int(moreira_palma[1] * sy)
        cv2.circle(prev, (px, py), 5, VERMELHO, 1, cv2.LINE_AA)
        cv2.line(prev, (px - 9, py), (px - 6, py), VERMELHO, 1)
        cv2.line(prev, (px + 6, py), (px + 9, py), VERMELHO, 1)
        cv2.line(prev, (px, py - 9), (px, py - 6), VERMELHO, 1)
        cv2.line(prev, (px, py + 6), (px, py + 9), VERMELHO, 1)
    return prev


class MoreiraCam(threading.Thread):
    # thread que so le a webcam na velocidade dela e segura o ultimo quadro
    def __init__(self, indice=cfg.CAM_INDICE):
        super().__init__(daemon=True, name="camera")
        self.indice = indice
        self.rodando = True
        self.sem_camera = False
        self.status = "Starting camera"
        self.exposicao_rapida = False
        self._trocar_exposicao = False
        self._novo = threading.Condition()
        self._quadro = None
        self._t = 0.0
        self._n = 0

    def esperar_quadro(self, ultimo_n, timeout=0.5):
        # entrega o ultimo quadro; sem novidade depois de ultimo_n, devolve o mesmo
        with self._novo:
            self._novo.wait_for(lambda: self._n != ultimo_n or not self.rodando, timeout)
            return self._quadro, self._t, self._n

    def alternar_exposicao(self):
        self.exposicao_rapida = not self.exposicao_rapida
        self._trocar_exposicao = True

    def _aplicar_exposicao(self, cap):
        if self.exposicao_rapida:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
            cap.set(cv2.CAP_PROP_EXPOSURE, cfg.EXPOSICAO_RAPIDA)
        else:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        log.info("exposicao %s", "rapida (30 fps)" if self.exposicao_rapida else "automatica")

    def abrir(self):
        apis = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if sys.platform == "win32" else [cv2.CAP_ANY]
        for api in apis:
            cap = cv2.VideoCapture(self.indice, api)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.CAM_W)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.CAM_H)
                cap.set(cv2.CAP_PROP_FPS, 30)
                ok, _ = cap.read()
                if ok:
                    log.info("camera %d aberta via %s (%dx%d)", self.indice, cap.getBackendName(),
                             int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
                    if self.exposicao_rapida:
                        self._aplicar_exposicao(cap)
                    return cap
            cap.release()
        return None

    def run(self):
        cap = None
        falhas = 0
        while self.rodando:
            if cap is None:
                # a minha webcam cai e volta do nada, por isso insiste
                cap = self.abrir()
                if cap is None:
                    if not self.sem_camera:
                        log.warning("nao achei camera no indice %d, seguindo o mouse e tentando de novo", self.indice)
                    self.sem_camera = True
                    self.status = "No camera"
                    time.sleep(2.0)
                    continue
                self.sem_camera = False
                self.status = "Starting camera"
                falhas = 0

            if self._trocar_exposicao:
                self._aplicar_exposicao(cap)
                self._trocar_exposicao = False

            ok, frame = cap.read()
            agora = time.perf_counter()
            if not ok:
                falhas += 1
                if falhas >= 30:
                    log.warning("camera parou de mandar imagem, tentando abrir de novo")
                    self.status = "Camera lost"
                    cap.release()
                    cap = None
                    time.sleep(1.0)
                else:
                    time.sleep(0.01)
                continue
            falhas = 0
            with self._novo:
                self._quadro, self._t = frame, agora
                self._n += 1
                self._novo.notify_all()
        if cap is not None:
            cap.release()


class MoreiraRastreio(threading.Thread):
    # le o ultimo quadro, passa no mediapipe, filtra a palma e confere os gestos
    def __init__(self, cam):
        super().__init__(daemon=True, name="rastreio")
        self.cam = cam
        self.rodando = True
        self.trava = threading.Lock()
        self.leitura = Leitura()
        self.filtro = FiltroEuro(cfg.FILTRO_MIN, cfg.FILTRO_BETA, cfg.FILTRO_D)
        self.niveis = None
        self.tempos = deque(maxlen=30)
        self.fechada = {}       # "Left"/"Right" -> se a mao ta fechada
        self.t_fechou = {}
        self.visto = {}
        self.guia = None        # mao que controla o olho agora
        self.piscadas = 0
        self.letras = 0

    def pegar(self):
        with self.trava:
            return self.leitura

    def publicar(self, **campos):
        leitura = Leitura(piscadas=self.piscadas, letras=self.letras,
                          exposicao_rapida=self.cam.exposicao_rapida, **campos)
        with self.trava:
            self.leitura = leitura

    def run(self):
        # o import do mediapipe leva uns segundos; fazendo aqui dentro a janela
        # nao fica esperando
        import mediapipe as mp
        maos = mp.solutions.hands.Hands(max_num_hands=2, model_complexity=0,
                                        min_detection_confidence=0.6, min_tracking_confidence=0.5)
        n = 0
        while self.rodando:
            frame, t_quadro, n_novo = self.cam.esperar_quadro(n)
            if n_novo == n or frame is None:
                # sem quadro novo: camera ainda abrindo, caiu ou nem tem
                self.filtro.reset()
                self.publicar(status=self.cam.status, sem_camera=self.cam.sem_camera)
                continue
            n = n_novo
            self.processar(maos, frame, t_quadro)
        maos.close()

    def clarear(self, frame):
        # no escuro o modelo nao enxerga a mao, entao estica os niveis antes.
        # eles mudam devagar pra imagem nao ficar pulsando
        lo, hi = np.percentile(cv2.cvtColor(frame[::8, ::8], cv2.COLOR_BGR2GRAY), (3, 99.7))
        if self.niveis is None:
            self.niveis = (lo, hi)
        else:
            self.niveis = (self.niveis[0] * 0.9 + lo * 0.1, self.niveis[1] * 0.9 + hi * 0.1)
        lo, hi = self.niveis
        escala = 255.0 / max(hi - lo, 8.0)
        return cv2.convertScaleAbs(frame, alpha=escala, beta=-lo * escala)

    def processar(self, maos, frame, t_quadro):
        frame = cv2.flip(frame, 1)      # espelhado, senao o olho vai pro lado contrario da mao
        h, w = frame.shape[:2]
        if w > cfg.CAM_W:               # algumas cameras nao respeitam a resolucao pedida
            frame = cv2.resize(frame, (cfg.CAM_W, cfg.CAM_W * h // w), interpolation=cv2.INTER_AREA)
            h, w = frame.shape[:2]
        frame = self.clarear(frame)

        ini = time.perf_counter()
        res = maos.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        modelo_ms = (time.perf_counter() - ini) * 1000

        moreira_maos = []
        if res.multi_hand_landmarks:
            for lm, lado in zip(res.multi_hand_landmarks, res.multi_handedness):
                nome = lado.classification[0].label
                if any(nome == n for n, _ in moreira_maos):
                    nome += "2"         # de vez em quando as duas vem como Left
                moreira_maos.append((nome, [(p.x * w, p.y * h) for p in lm.landmark]))
        self.checar_gestos(moreira_maos, time.perf_counter())

        # com duas maos, o olho segue a que ta na caixa, e se der a mesma de antes
        moreira_box = (cfg.BOX[0] * w, cfg.BOX[1] * h, cfg.BOX[2] * w, cfg.BOX[3] * h)
        leituras = [(nome,) + ler_mao(pts, moreira_box) for nome, pts in moreira_maos]
        if leituras:
            na_caixa = [l for l in leituras if l[2] is not None] or leituras
            escolhida = next((l for l in na_caixa if l[0] == self.guia), na_caixa[0])
            self.guia, moreira_palma, moreira_alvo, status = escolhida
        else:
            moreira_palma, moreira_alvo, status = ler_mao(None, moreira_box)

        vel = (0.0, 0.0)
        if moreira_alvo is not None:
            alvo, dx = self.filtro(moreira_alvo, t_quadro)
            moreira_alvo, vel = (float(alvo[0]), float(alvo[1])), (float(dx[0]), float(dx[1]))
        else:
            self.filtro.reset()

        self.tempos.append(t_quadro)
        fps = (len(self.tempos) - 1) / (self.tempos[-1] - self.tempos[0]) if len(self.tempos) > 1 else 0.0
        desenho = [(pts, self.fechada.get(nome, False)) for nome, pts in moreira_maos]
        self.publicar(
            status=status,
            preview=montar_preview(frame, desenho, moreira_box, moreira_palma),
            palma=None if moreira_palma is None else (100 * moreira_palma[0] / w, 100 * moreira_palma[1] / h),
            alvo=moreira_alvo,
            vel=vel,
            t_quadro=t_quadro,
            maos=tuple((nome, self.fechada.get(nome, False)) for nome, _ in moreira_maos),
            gesto=self.nome_gesto(moreira_maos),
            landmarks=21 * len(moreira_maos),
            fps=fps,
            modelo_ms=modelo_ms,
            latencia_ms=(time.perf_counter() - t_quadro) * 1000,
        )

    def checar_gestos(self, moreira_maos, agora):
        fecharam = []
        for lado, pts in moreira_maos:
            self.visto[lado] = agora
            antes = self.fechada.get(lado, False)
            fechada = abertura_mao(pts) < (cfg.ABRE if antes else cfg.FECHA)
            if fechada and not antes:
                fecharam.append(lado)
                self.t_fechou[lado] = agora
            self.fechada[lado] = fechada
        for lado in list(self.fechada):
            if agora - self.visto[lado] > cfg.ESQUECE_MAO:
                del self.fechada[lado], self.visto[lado]
                self.t_fechou.pop(lado, None)

        if not fecharam:
            return
        fechadas = [self.t_fechou[lado] for lado, f in self.fechada.items() if f]
        if len(fechadas) >= 2 and max(fechadas) - min(fechadas) <= cfg.DUAS_JUNTAS:
            self.letras += 1
            log.info("as duas maos fecharam juntas -> letra")
        else:
            self.piscadas += 1

    def nome_gesto(self, moreira_maos):
        if not moreira_maos:
            return "--"
        fechadas = sum(self.fechada.get(nome, False) for nome, _ in moreira_maos)
        if fechadas >= 2:
            return "double fist"
        if fechadas == 1:
            return "fist"
        return "open hand" if len(moreira_maos) == 1 else "open hands"
