# olho vermelho desenhado com caracteres
# vem do crimson_eye (mesma grade de caracteres e paleta de 8 bits), so que o
# olho e outro: iris enorme raiada, anel preto em volta e brilho na pupila.
# a direcao do olhar vem de fora, por olhar_para()
#
# por que roda rapido:
#  - toda combinacao (cor, brilho, caractere) ja vira um bloquinho, o quadro sai de tiles[cod]
#  - a matematica da esfera e da iris so roda nas celulas com o olho aberto
#  - palpebras e fundo ficam em cache enquanto o olho nao pisca
#  - scanline faz parte do bloquinho, entao sai de graca

import math
import random

import numpy as np
import pygame

import config as cfg

CW, CH = 6, 8                  # tamanho da celula em px
CHARS = " .:-=+*xX#%@"         # ordem de densidade, do vazio ao cheio
BRANCO = (240, 222, 214)       # branco meio rosado
VERMELHO = (232, 36, 52)
CIANO = (64, 204, 214)
VINHO = (128, 18, 34)
CORES = (BRANCO, VERMELHO, CIANO, VINHO)
BR, VM, CI, VN = range(4)
NIVEIS = 12                    # degraus de brilho por cor
AA = 4                         # niveis de suavizacao da letra
FUNDO_CEL = 0.42               # tinta no fundo da celula pra nao ficar cheio de buraco
SCANLINE = 0.78                # brilho que sobra nas linhas 3 e 7 de cada celula

DUR_PISCA = 0.28
TAM_LETRA = 1.05               # altura da letra comparada ao raio da pupila
IGUAL = CHARS.index("=")
TRACO = CHARS.index("-")
CHEIO = CHARS.index("#")


def suave(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def montar_tiles(fonte):
    nch = len(CHARS)
    glifos = np.zeros((nch, CH, CW), np.float32)
    for i, c in enumerate(CHARS[1:], 1):
        txt = fonte.render(c, True, (255, 255, 255))
        cel = pygame.Surface((CW, CH), pygame.SRCALPHA)
        cel.blit(txt, ((CW - txt.get_width()) // 2, (CH - txt.get_height()) // 2))
        glifos[i] = pygame.surfarray.array_alpha(cel).T / 255.0
    aa = np.rint(glifos * AA).astype(np.int32)

    paleta = [(0, 0, 0)]
    for cor in CORES:
        for q in range(NIVEIS):
            luz = (q + 1) / NIVEIS
            for k in range(AA + 1):
                f = luz * (FUNDO_CEL + (1 - FUNDO_CEL) * k / AA)
                paleta.append(tuple(min(255, int(c * f)) for c in cor))

    def base(ci, q):
        return 1 + (ci * NIVEIS + q) * (AA + 1)

    tiles = [np.zeros((CH, CW), np.int32)]
    for ci in range(len(CORES)):
        for q in range(NIVEIS):
            q_scan = int(q * SCANLINE)
            for ch in range(nch):
                tile = base(ci, q) + aa[ch]
                tile[3::4] = base(ci, q_scan) + aa[ch][3::4]
                tiles.append(tile)
    return paleta, np.array(tiles, np.uint8)


def imagem_letra(letra):
    # renderiza a letra enorme e corta as sobras, depois e so diminuir
    f = pygame.font.SysFont("arial", 240, bold=True)
    a = pygame.surfarray.array3d(f.render(letra, True, (255, 255, 255), (0, 0, 0)))[:, :, 0]
    xs, ys = np.nonzero(a > 128)
    a = a[xs.min():xs.max() + 1, ys.min():ys.max() + 1]
    return pygame.surfarray.make_surface(np.repeat(a[:, :, None], 3, 2))


class MoreiraOlho:
    def __init__(self, larg, alt, seed=7):
        pygame.font.init()
        self.cols, self.lins = larg // CW, alt // CH
        self.w, self.h = self.cols * CW, self.lins * CH
        self.s = s = self.w / 960.0          # os numeros foram acertados numa tela de 960 px
        self.rng = np.random.default_rng(seed)
        self.paleta, self.tiles = montar_tiles(pygame.font.SysFont("consolas,couriernew", 9))

        self.raio = 400 * s
        self.abertura = 360 * s              # meia largura da abertura do olho
        self.ang_iris = 0.62
        self.ang_anel = 0.685
        self.ang_pupila = 0.26
        self.desce = 10 * s                  # sobe o olho um pouquinho

        cx = (np.arange(self.cols) + 0.5) * CW - self.w / 2
        cy = (np.arange(self.lins) + 0.5) * CH - self.h / 2 + self.desce
        X, Y = np.meshgrid(cx, cy)
        self.X, self.Y = X.astype(np.float32), Y.astype(np.float32)
        R = self.raio
        self.na_esfera = X ** 2 + Y ** 2 < R ** 2
        Z = np.sqrt(np.maximum(R ** 2 - X ** 2 - Y ** 2, 0.0))
        self.Nx, self.Ny, self.Nz = (np.ascontiguousarray(n / R, np.float32) for n in (X, Y, Z))
        luz = np.array([-0.40, -0.60, 0.70])
        luz /= np.linalg.norm(luz)
        self.luz = np.clip(self.Nx * luz[0] + self.Ny * luz[1] + self.Nz * luz[2], 0.0, 1.0)

        aw = self.abertura
        curva = np.clip(1.0 - (X / aw) ** 2, 0.0, 1.0)
        incl = -0.03 * X
        self.cima = (-172 * s * curva ** 0.70 + incl).astype(np.float32)
        self.baixo = (150 * s * curva ** 0.90 + incl).astype(np.float32)
        self.dentro_w = np.abs(X) < aw
        self.dist_canto = np.hypot(np.abs(X) - aw, Y + 0.03 * np.sign(X) * aw).astype(np.float32)

        # ruido sorteado uma vez so, vira textura
        L, C = self.lins, self.cols
        self.ruido = self.rng.random((L, C), np.float32)
        self.tremido = self.rng.uniform(-0.5, 0.5, (L, C)).astype(np.float32)
        self.manchas_a = self._manchas(6)
        self.manchas_b = self._manchas(9)
        self.cor_fundo = self.rng.choice([BR, VM, VN], (L, C), p=[0.40, 0.42, 0.18]).astype(np.int32)
        self.char_mancha = np.where(self.ruido > 0.6, IGUAL, TRACO).astype(np.int32)
        self.base_aberto = None

        self.img_letra = imagem_letra(cfg.LETRA)
        self.prop_letra = self.img_letra.get_width() / self.img_letra.get_height()
        self.letra = False
        self.letra_pendente = None

        self.alvo = None                     # alvo (x, y) entre -1 e 1, quem manda e o main
        self.alvo_ant = None
        self.mira = (0.0, 0.0)               # alvo que o olho esta usando de fato
        self.passeio = (0.0, 0.0)
        self.prox_passeio = 1.0
        self.yaw = self.pitch = 0.0
        self.pupila = 1.0
        self.overdrive = 0.0
        self.glitch = 0.0
        self.t_glitch = -1.0
        self.dur_glitch = 0.35
        self.forca_glitch = 1.0
        self.prox_glitch = 4.0
        self.t_pisca = -1.0
        self.prox_pisca = 3.5
        self.sacada = np.zeros(2)
        self.prox_sacada = 0.8

    def _manchas(self, bloco):
        bl = max(2, round(bloco * self.cols / 160))
        m = self.rng.random((self.lins // bl + 2, self.cols // bl + 2))
        m = np.kron(m, np.ones((bl, bl)))[:self.lins, :self.cols]
        meio = max(1, bl // 2)
        for _ in range(3):
            m = (m + np.roll(m, meio, 0) + np.roll(m, -meio, 0) + np.roll(m, meio, 1) + np.roll(m, -meio, 1)) / 5
        return ((m - m.min()) / (m.max() - m.min())).astype(np.float32)

    def nova_surface(self):
        sup = pygame.Surface((self.w, self.h), depth=8)
        sup.set_palette(self.paleta)
        return sup

    # chamadas de fora

    def olhar_para(self, alvo):
        self.alvo = alvo

    def piscar(self):
        if self.t_pisca < 0:
            self.t_pisca = 0.0

    def dar_glitch(self, forca=1.0, dur=0.35):
        self.t_glitch = 0.0
        self.forca_glitch = forca
        self.dur_glitch = dur

    def trocar_letra(self):
        # alterna a letra, mas a troca so acontece com a palpebra fechada (fica melhor)
        atual = self.letra if self.letra_pendente is None else self.letra_pendente
        self.letra_pendente = not atual
        self.piscar()
        self.dar_glitch(0.8, 0.3)

    # movimento

    def atualizar(self, t, dt):
        if self.alvo is not None:
            ax, ay = self.alvo
            k = min(1.0, dt * cfg.VELOCIDADE_OLHO)
        else:
            # sem alvo: o olho passeia por conta propria
            if t >= self.prox_passeio:
                self.passeio = (random.uniform(-0.5, 0.5), random.uniform(-0.35, 0.35))
                self.prox_passeio = t + random.uniform(1.0, 3.2)
            ax, ay = self.passeio
            k = min(1.0, dt * 5.0)
        ax = max(-1.15, min(1.15, ax))
        ay = max(-1.15, min(1.15, ay))
        self.mira = (ax, ay)
        self.yaw += (ax * cfg.ALCANCE_X - self.yaw) * k
        self.pitch += (ay * cfg.ALCANCE_Y - self.pitch) * k

        # mao rapida liga o overdrive: pupila contrai e o glitch aumenta
        vel = 0.0
        if self.alvo is not None and self.alvo_ant is not None and dt > 0:
            vel = math.hypot(self.alvo[0] - self.alvo_ant[0], self.alvo[1] - self.alvo_ant[1]) / dt
        self.alvo_ant = self.alvo
        od = max(0.0, min(1.0, (vel - 6.0) / 10.0))
        self.overdrive += (od - self.overdrive) * min(1.0, dt * (8.0 if od > self.overdrive else 1.2))

        alvo_p = (1.0 - 0.32 * self.overdrive) * (1.0 + 0.04 * math.sin(t * 0.8))
        vp = 9.0 if alvo_p < self.pupila else 2.0      # contrai ligeiro, dilata sem pressa
        self.pupila += (alvo_p - self.pupila) * min(1.0, dt * vp)

        if self.t_pisca < 0 and t >= self.prox_pisca:
            self.t_pisca = 0.0
        if self.t_pisca >= 0:
            self.t_pisca += dt
            if self.t_pisca >= DUR_PISCA:
                self.t_pisca = -1.0
                self.prox_pisca = t + random.uniform(2.5, 6.0)
        if self.letra_pendente is not None and (self.t_pisca < 0 or self.t_pisca > DUR_PISCA * 0.5):
            self.letra = self.letra_pendente
            self.letra_pendente = None

        if self.t_glitch < 0 and t >= self.prox_glitch:
            self.dar_glitch(random.uniform(0.6, 1.0))
        pico = 0.0
        if self.t_glitch >= 0:
            self.t_glitch += dt
            f = self.t_glitch / self.dur_glitch
            if f >= 1.0:
                self.t_glitch = -1.0
                self.prox_glitch = t + random.uniform(3.5, 7.5)
            else:
                pico = math.sin(math.pi * f) * self.forca_glitch
        self.glitch = min(1.0, 0.04 + 0.85 * pico + 0.35 * self.overdrive)

        # micro saltos, olho de verdade nunca para
        if t >= self.prox_sacada:
            self.sacada = np.array([random.uniform(-1, 1), random.uniform(-1, 1)]) * 0.012
            self.prox_sacada = t + random.uniform(0.4, 1.6)
        self.sacada *= max(0.0, 1.0 - dt * 3.0)

    # render

    def _base(self, fecha):
        # o que depende so das palpebras (area aberta, sombra, fundo) nao muda com
        # o olho aberto, entao calcula uma vez e reaproveita
        if fecha == 0.0 and self.base_aberto is not None:
            return self.base_aberto
        s, X, Y = self.s, self.X, self.Y
        cima = self.cima + (self.baixo - self.cima) * (fecha * 0.97)
        baixo = self.baixo - (self.baixo - self.cima) * (fecha * 0.05)
        olho = (Y > cima) & (Y < baixo) & self.dentro_w & self.na_esfera
        idx = np.flatnonzero(olho)

        borda = np.minimum(Y - cima, baixo - Y).ravel()[idx]
        lado = np.abs(X.ravel()[idx])
        sombra = 0.40 + 0.60 * suave(0.0, 45 * s, borda)
        sombra *= 1.0 - 0.45 * suave(0.55 * self.abertura, self.abertura, lado)

        fora = ~olho
        dist = np.where(self.dentro_w, np.maximum(cima - Y, Y - baixo), self.dist_canto)
        longe = suave(8 * s, 110 * s, dist)                       # vai de 0 na borda do olho ate 1 bem longe
        pele = fora & (self.ruido > 0.38) & (longe > 0.05)        # pele vinho, bem escura
        base = {
            "idx": idx,
            "nx": self.Nx.ravel()[idx], "ny": self.Ny.ravel()[idx], "nz": self.Nz.ravel()[idx],
            "luz": self.luz.ravel()[idx],
            "sombra": sombra,
            "rosado": self.ruido.ravel()[idx] < 0.06 + 0.15 * (1.0 - sombra),   # pintinhas vermelhas
            "fora": fora,
            "B_pele": np.where(pele, (0.04 + 0.60 * self.tremido ** 2) * longe, 0.0).astype(np.float32),
            "K_pele": np.where(pele, VN, BR).astype(np.int32),
            "pode_mancha": fora & (self.ruido > 0.22) & (longe > 0.3),
            "poeira": fora & (self.ruido > 0.975),
            "B_fundo": ((0.22 + 0.50 * self.ruido) * longe).astype(np.float32),
        }
        if fecha == 0.0:
            self.base_aberto = base
        return base

    def _fundo(self, t, base):
        # manchas de "=" que mudam devagar e umas faiscas soltas
        mistura = 0.5 + 0.5 * math.sin(t * 0.35)
        m = self.manchas_a * mistura + self.manchas_b * (1.0 - mistura)
        mancha = base["pode_mancha"] & (m > 0.68 - 0.12 * self.glitch)
        faisca = base["fora"] & (self.rng.random((self.lins, self.cols), np.float32) < 0.002 + 0.04 * self.glitch)
        fundo = mancha | faisca | base["poeira"]
        B = np.where(fundo, base["B_fundo"] * (1.0 + 0.5 * self.glitch), base["B_pele"])
        K = np.where(fundo, self.cor_fundo, base["K_pele"])
        F = np.where(mancha, self.char_mancha, -1)
        return B, K, F

    def desenhar(self, t, sup):
        f32 = np.float32
        yaw = self.yaw + 0.0007 * math.sin(t * 9.1) + self.sacada[0]
        pitch = self.pitch + 0.0006 * math.sin(t * 10.7 + 0.5) + self.sacada[1]
        g = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
        u = np.array([g[2], 0.0, -g[0]])
        u /= np.linalg.norm(u)
        v = np.cross(g, u)

        fecha = 0.0
        if self.t_pisca >= 0:
            fecha = math.sin(math.pi * min(1.0, self.t_pisca / DUR_PISCA))
        base = self._base(fecha)
        B, K, F = self._fundo(t, base)

        # na esfera: angulo entre cada celula e o olhar, e o giro em torno dele
        idx, nx, ny, nz = base["idx"], base["nx"], base["ny"], base["nz"]
        luz, sombra = base["luz"], base["sombra"]
        ang = np.arccos(np.clip(nx * f32(g[0]) + ny * f32(g[1]) + nz * f32(g[2]), -1.0, 1.0))
        a = nx * f32(u[0]) + nz * f32(u[2])
        b = nx * f32(v[0]) + ny * f32(v[1]) + nz * f32(v[2])
        giro = np.arctan2(b, a)

        # esclera e as veias
        alc = np.clip((ang - self.ang_anel) / 0.8, 0.0, 1.0)
        v1 = np.abs(np.sin(giro * 9.0 + 2.4 * np.sin(ang * 8.0 + giro * 3.0)))
        v2 = np.abs(np.sin(giro * 15.0 + 1.6 * np.sin(ang * 12.0 - giro * 2.0) + 1.3))
        veia = ((v1 < 0.09 * alc) | (v2 < 0.05 * alc)) & (ang > self.ang_anel + 0.05)
        bb = np.where(veia, 0.75 * sombra, (0.68 + 0.32 * luz) * sombra)
        cc = np.where(veia | base["rosado"] | (sombra < 0.5), VM, BR)

        # iris com raios vermelhos mais grossos na ponta
        rd = ang / self.ang_iris
        na_iris = rd < 0.94 + 0.05 * np.cos(23 * giro + 1.0)       # contorno meio torto
        raio = (0.55 * np.cos(18 * giro + 1.2 * np.sin(5 * giro + 0.7))
                + 0.30 * np.cos(29 * giro + 2.1)
                + 0.15 * np.cos(7 * giro + 0.4))
        comp = 0.5 + 0.5 * np.cos(11 * giro + 1.9)                 # raios de tamanhos diferentes
        risco = raio > 0.20 - 0.35 * rd + 0.25 * comp * (1.0 - rd)
        rp = self.ang_pupila * self.pupila / self.ang_iris
        colar = suave(rp, rp + 0.07, rd)                           # sombra junto da pupila
        ib = np.where(risco, 1.0, 0.82) * (0.80 + 0.20 * luz) * (0.55 + 0.45 * colar) * sombra
        ic = np.where(risco, VM, np.where(colar < 0.5, VN, BR))
        bb = np.where(na_iris, ib, bb)
        cc = np.where(na_iris, ic, cc)

        bb[np.abs(ang - self.ang_anel) < 0.014] = 0.0              # o anel preto

        # pupila escura e o reflexo
        ap = self.ang_pupila * self.pupila
        sp = math.sin(ap)
        pup = ang < ap
        bb[pup] = 0.05
        cc[pup] = VN
        cc[(ang >= ap) & (ang < ap + 0.015)] = VN
        h = np.exp(-((a / sp + 0.30) ** 2 + (b / sp + 0.36) ** 2) / 0.035)
        bri = pup & (h > 0.10)
        bb[bri] = 0.20 + 0.80 * h[bri]
        cc[bri] = BR

        B.ravel()[idx] = bb
        K.ravel()[idx] = cc
        F.ravel()[idx] = -1
        if self.letra:
            self._letra_na_pupila(B, K, F, idx[pup], g, yaw, pitch, sp)

        # contorno vermelho num lado e ciano no outro, cara de fotocopia torta
        d = 1 + int(self.glitch * 3)
        K[(np.roll(B, d, 1) - B > 0.25) & (B > 0.04)] = VM
        K[(np.roll(B, -d, 1) - B > 0.25) & (B > 0.04)] = CI

        n = len(CHARS) - 1
        nivel = B * n + self.tremido * (0.6 + 0.4 * math.sin(t * 2.7))
        ch = np.where(F >= 0, F, np.clip(np.rint(nivel), 1, n).astype(np.int32))
        q = np.clip(np.rint((0.25 + 0.80 * B) * (NIVEIS - 1)), 0, NIVEIS - 1).astype(np.int32)
        cod = np.where(B > 0.02, 1 + (K * NIVEIS + q) * len(CHARS) + ch, 0)

        # no glitch umas faixas de linhas escorregam pro lado
        if self.glitch > 0.15:
            for _ in range(int(self.glitch * 10)):
                y0 = int(self.rng.integers(0, self.lins))
                alt = int(self.rng.integers(1, 2 + int(6 * self.glitch)))
                desl = int(self.rng.choice((-1, 1)) * self.rng.integers(2, 4 + int(20 * self.glitch)))
                cod[y0:y0 + alt] = np.roll(cod[y0:y0 + alt], desl, axis=1)

        self._pintar(sup, cod)

    def _letra_na_pupila(self, B, K, F, idx_pup, g, yaw, pitch, sp):
        # letra centrada na pupila, achatando conforme o olho gira
        L, C = self.lins, self.cols
        rp = self.raio * sp
        lh = TAM_LETRA * rp * math.cos(pitch)
        lw = TAM_LETRA * rp * self.prop_letra * math.cos(yaw)
        nl, nc = max(3, round(lh / CH)), max(3, round(lw / CW))
        peq = pygame.transform.smoothscale(self.img_letra, (nc, nl))
        mascara = pygame.surfarray.array3d(peq)[:, :, 0].T > 100
        l0 = round((self.raio * g[1] + self.h / 2 - self.desce) / CH - nl / 2)
        c0 = round((self.raio * g[0] + self.w / 2) / CW - nc / 2)
        la, lb = max(0, l0), min(L, l0 + nl)
        ca, cb = max(0, c0), min(C, c0 + nc)
        if la >= lb or ca >= cb:
            return
        letra = np.zeros((L, C), bool)
        letra[la:lb, ca:cb] = mascara[la - l0:lb - l0, ca - c0:cb - c0]
        na_pup = np.zeros((L, C), bool)
        na_pup.ravel()[idx_pup] = True
        letra &= na_pup
        B[letra] = 1.0
        K[letra] = VM
        F[letra] = CHEIO

    def _pintar(self, sup, cod):
        # joga os bloquinhos direto nos pixels da surface, sem copia intermediaria
        L, C = self.lins, self.cols
        px = pygame.surfarray.pixels2d(sup)
        passo = sup.get_pitch()
        destino = np.lib.stride_tricks.as_strided(px, (L, CH, C, CW), (CH * passo, passo, CW, 1))
        destino[...] = self.tiles[cod].transpose(0, 2, 1, 3)
        del destino, px            # libera a surface pro blit
