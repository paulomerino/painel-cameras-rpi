"""Testes das partes puras do painel (configuração e limpeza de fotos).

Rodam em qualquer máquina com Pillow instalado (no Pi: python3-pil):
    python3 -m unittest discover -s tests -v
"""
import importlib.util
import os
import tempfile
import time
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def carregar(env=None):
    """Importa painel-cameras.py como módulo, com variáveis de ambiente de teste."""
    antigas = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        spec = importlib.util.spec_from_file_location("painel", os.path.join(RAIZ, "painel-cameras.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in antigas.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def criar(caminho, tamanho=1000, dias_atras=0):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "wb") as f:
        f.write(b"x" * tamanho)
    t = time.time() - dias_atras * 86400
    os.utime(caminho, (t, t))


class TestCameras(unittest.TestCase):
    def test_descobre_cameras_em_ordem_numerica(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        env = {}
        for n in (10, 2, 1):
            env.update({f"CAM{n}_USER": "u", f"CAM{n}_PASS": "p", f"CAM{n}_HOST": f"10.0.0.{n}"})
        self.assertEqual([c["id"] for c in m.carregar_cameras(env)], ["CAM1", "CAM2", "CAM10"])

    def test_padroes_e_opcionais(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        env = {"CAM1_USER": "u", "CAM1_PASS": "p", "CAM1_HOST": "10.0.0.1"}
        c = m.carregar_cameras(env)[0]
        self.assertEqual((c["porta"], c["caminho"], c["transporte"], c["nome"]), (554, "/onvif1", "udp", "Câmera 1"))
        env.update({"CAM1_PORTA": "8554", "CAM1_CAMINHO": "/stream", "CAM1_TRANSPORTE": "TCP", "CAM1_NOME": "Sala"})
        c = m.carregar_cameras(env)[0]
        self.assertEqual((c["porta"], c["caminho"], c["transporte"], c["nome"]), (8554, "/stream", "tcp", "Sala"))

    def test_ignora_camera_sem_host(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        self.assertEqual(m.carregar_cameras({"CAM1_USER": "u", "CAM1_PASS": "p"}), [])

    def test_senha_some_dos_erros(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        msg = m.limpar("falhou rtsp://admin:a b/c@host e a b/c de novo", "a b/c")
        self.assertNotIn("a b/c", msg)
        self.assertIn("***", msg)

    def test_senha_com_caracteres_especiais_no_arquivo(self):
        with tempfile.TemporaryDirectory() as d:
            arq = os.path.join(d, "x.env")
            with open(arq, "w", encoding="utf-8") as f:
                f.write("# comentario\nCAM1_PASS=a$b\"c\\d=e\n")
            m = carregar({"PAINEL_CONFIG": arq})
            self.assertEqual(m._CFG["CAM1_PASS"], 'a$b"c\\d=e')


class TestLimpeza(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def fotos(self):
        return sorted(
            os.path.relpath(os.path.join(r, f), self.dir).replace(os.sep, "/")
            for r, _, fs in os.walk(self.dir) for f in fs
        )

    def test_apaga_por_idade_e_remove_pastas_vazias(self):
        criar(f"{self.dir}/CAM1/2026-11-01/10-00-00.jpg", dias_atras=12)
        criar(f"{self.dir}/CAM1/2026-11-14/10-00-00.jpg", dias_atras=0)
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": self.dir, "PAINEL_RETENCAO_DIAS": "7"})
        m.limpar_gravacoes()
        self.assertEqual(self.fotos(), ["CAM1/2026-11-14/10-00-00.jpg"])
        self.assertFalse(os.path.exists(f"{self.dir}/CAM1/2026-11-01"))

    def test_apaga_por_tamanho_as_mais_antigas_primeiro(self):
        for dia, hora in (("13", "10"), ("13", "11"), ("14", "10"), ("14", "11"), ("14", "12")):
            criar(f"{self.dir}/CAM1/2026-11-{dia}/{hora}-00-00.jpg", tamanho=100_000)
        # limite de ~300 KB (alvo 90% = ~270 KB): sobram as 2 mais novas
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": self.dir, "PAINEL_LIMITE_GB": "0.0003"})
        m.limpar_gravacoes()
        self.assertEqual(self.fotos(), ["CAM1/2026-11-14/11-00-00.jpg", "CAM1/2026-11-14/12-00-00.jpg"])

    def test_nao_apaga_nada_dentro_dos_limites(self):
        criar(f"{self.dir}/CAM1/2026-11-14/10-00-00.jpg")
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": self.dir})
        m.limpar_gravacoes()
        self.assertEqual(len(self.fotos()), 1)

    def test_pasta_inexistente_nao_quebra(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": self.dir + "/nada"})
        m.limpar_gravacoes()


CAM = {"id": "CAM1", "nome": "Câmera 1", "host": "10.0.0.1", "porta": 554, "caminho": "/onvif1", "transporte": "udp"}


class TestConexaoContinua(unittest.TestCase):
    def test_padroes_de_gravacao(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        self.assertEqual((m.GRAVAR_INTERVALO, m.RETENCAO_DIAS, m.SO_CHAVES), (10, 5, True))

    def test_url_escapa_usuario_e_senha(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        url = m.url_rtsp(CAM, "adm@in", "p#s/s:w")
        self.assertEqual(url, "rtsp://adm%40in:p%23s%2Fs%3Aw@10.0.0.1:554/onvif1")

    def test_comando_decodifica_so_quadros_chave_antes_da_entrada(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_PAUSA": "10"})
        cmd = m.comando_continuo(CAM, "u", "p", 1174, 624)
        self.assertEqual(cmd[cmd.index("-skip_frame") + 1], "nokey")
        self.assertLess(cmd.index("-skip_frame"), cmd.index("-i"))  # é opção de entrada
        grafo = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("gte(t-prev_selected_t,10)", grafo)  # 1 quadro a cada PAUSA s
        self.assertIn("scale=1174:624", grafo)
        self.assertEqual(cmd.count("-atomic_writing"), 2)  # a tela nunca lê JPEG pela metade
        self.assertEqual(cmd[-1], f"{m.PASTA}/CAM1.jpg")
        saida_original = cmd[cmd.index("[f]") + 11]  # logo depois das opções do -map [f]
        self.assertTrue(saida_original.endswith("CAM1.full.jpg"))

    def test_altura_max_reduz_antes_de_dividir_as_saidas(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        env = {"CAM1_USER": "u", "CAM1_PASS": "p", "CAM1_HOST": "10.0.0.1", "CAM1_ALTURA_MAX": "720"}
        cam = m.carregar_cameras(env)[0]
        self.assertEqual(cam["altura_max"], 720)
        grafo = m.comando_continuo(cam, "u", "p", 587, 330)
        grafo = grafo[grafo.index("-filter_complex") + 1]
        self.assertIn("min(ih,720)", grafo)
        self.assertLess(grafo.index("min(ih,720)"), grafo.index("split=2"))
        sem = m.carregar_cameras({k: v for k, v in env.items() if k != "CAM1_ALTURA_MAX"})[0]
        self.assertEqual(sem["altura_max"], 0)
        self.assertNotIn("min(ih", m.comando_continuo(sem, "u", "p", 587, 330)[
            m.comando_continuo(sem, "u", "p", 587, 330).index("-filter_complex") + 1])

    def test_quadros_chave_pode_ser_desligado(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_SO_QUADROS_CHAVE": "0"})
        self.assertNotIn("-skip_frame", m.comando_continuo(CAM, "u", "p", 1174, 624))


class TestBarra(unittest.TestCase):
    def test_barra_isolada_igual_ao_topo_do_quadro_completo(self):
        from unittest import mock
        from PIL import Image
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        m.CAMERAS[:] = [CAM]
        m.estado["CAM1"] = {"ok": 1.0, "erro": None, "falhas": 0}
        larg, alt = 400, 300
        fundo = Image.effect_noise((larg, alt), 80).convert("RGB")
        topo = fundo.crop((0, 0, larg, m.BARRA))
        base = Image.blend(topo, Image.new("RGB", topo.size, (0, 0, 0)), 0.6)
        with mock.patch.object(m.time, "strftime", return_value="14/11  22:26:38"):
            quadro = m.montar_quadro(CAM, 0, larg, alt, fundo, base, 5.0)
            barra = m.desenhar_barra(CAM, 0, larg, base, 5.0)
        self.assertEqual(quadro.crop((0, 0, larg, m.BARRA)).tobytes(), barra.tobytes())

    def test_sem_sinal_nao_mexe_na_barra(self):
        from unittest import mock
        from PIL import Image
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        m.CAMERAS[:] = [CAM]
        m.estado["CAM1"] = {"ok": 1.0, "erro": None, "falhas": 0}
        fundo = Image.new("RGB", (400, 300), (30, 60, 90))
        base = Image.new("RGB", (400, m.BARRA), (0, 0, 0))
        with mock.patch.object(m.time, "strftime", return_value="x"):
            ok = m.montar_quadro(CAM, 0, 400, 300, fundo, base, 5.0)
            velho = m.montar_quadro(CAM, 0, 400, 300, fundo, base, 5.0 + m.SEM_SINAL + 1)
        self.assertNotEqual(ok.crop((0, 230, 400, 300)).tobytes(), velho.crop((0, 230, 400, 300)).tobytes())


class TestGrade(unittest.TestCase):
    def test_geometria(self):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        g = m.celulas(2, 1174, 624)
        self.assertEqual(g, [(0, m.BARRA, 587, 576), (587, m.BARRA, 587, 576)])
        self.assertEqual(len(m.celulas(4, 1000, 600)), 4)
        self.assertEqual(m.celulas(3, 1000, 600)[2][:2], (0, m.BARRA + (600 - m.BARRA) // 2))

    def test_grade_tem_cada_camera_no_seu_lugar(self):
        from unittest import mock
        from PIL import Image
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        cams = [CAM, dict(CAM, id="CAM2", nome="Quintal")]
        m.estado.update({c["id"]: {"ok": 1.0, "erro": None, "falhas": 0} for c in cams})
        geo = m.celulas(2, 400, 300)
        w, h = geo[0][2], geo[0][3]
        imgs = [Image.new("RGB", (w, h), (200, 0, 0)), Image.new("RGB", (w, h), (0, 0, 200))]
        with mock.patch.object(m.time, "strftime", return_value="x"):
            q = m.montar_grade(cams, geo, 400, 300, imgs, [1.0, 1.0])
        self.assertEqual(q.size, (400, 300))
        self.assertEqual(q.getpixel((10, 200)), (200, 0, 0))
        self.assertEqual(q.getpixel((390, 200)), (0, 0, 200))

    def test_camera_sem_imagem_nao_derruba_a_grade(self):
        from unittest import mock
        from PIL import Image
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        cams = [CAM, dict(CAM, id="CAM2", nome="Quintal")]
        m.estado.update({"CAM1": {"ok": 1.0, "erro": None, "falhas": 0},
                         "CAM2": {"ok": None, "erro": "x", "falhas": 1}})
        geo = m.celulas(2, 400, 300)
        img = Image.new("RGB", (geo[0][2], geo[0][3]), (0, 200, 0))
        with mock.patch.object(m.time, "strftime", return_value="x"):
            q = m.montar_grade(cams, geo, 400, 300, [img, None], [1.0, None])
        self.assertEqual(q.getpixel((10, 200)), (0, 200, 0))


class TestCameraOffline(unittest.TestCase):
    CAMS = [CAM, dict(CAM, id="CAM2", nome="Quintal")]

    def novo(self, ok1, ok2, seg1=0, seg2=0):
        m = carregar({"PAINEL_CONFIG": "/nao/existe"})
        m.estado.update({
            "CAM1": {"ok": ok1, "erro": None, "falhas": 0, "seguidos": seg1},
            "CAM2": {"ok": ok2, "erro": None, "falhas": 0, "seguidos": seg2},
        })
        return m

    def test_camera_sem_quadros_sai_da_tela_depois_do_limite(self):
        m = self.novo(1000.0, 1000.0)
        todas = {"CAM1", "CAM2"}
        # 59 s depois do último quadro: ainda na tela
        self.assertEqual(m.atualizar_ativas(self.CAMS, todas, 1059.0, 0.0), todas)
        # CAM2 parou; CAM1 continua entregando
        m.estado["CAM1"]["ok"] = 1100.0
        self.assertEqual(m.atualizar_ativas(self.CAMS, todas, 1100.0 + 5, 0.0), {"CAM1"})
        self.assertEqual(m.estado["CAM2"]["seguidos"], 0)

    def test_so_volta_depois_de_quadros_seguidos(self):
        m = self.novo(1100.0, 1100.0, seg1=5, seg2=2)
        self.assertEqual(m.atualizar_ativas(self.CAMS, {"CAM1"}, 1102.0, 0.0), {"CAM1"})  # 2 < 3 quadros
        m.estado["CAM2"]["seguidos"] = m.VOLTA_QUADROS
        self.assertEqual(m.atualizar_ativas(self.CAMS, {"CAM1"}, 1102.0, 0.0), {"CAM1", "CAM2"})

    def test_offline_com_quadro_velho_nao_volta_mesmo_com_contagem(self):
        m = self.novo(1060.0, 1000.0, seg2=10)  # CAM1 entrega; CAM2 parou há >60 s
        self.assertEqual(m.atualizar_ativas(self.CAMS, {"CAM1"}, 1000.0 + m.SEM_SINAL + 5, 0.0), {"CAM1"})

    def test_partida_da_tempo_para_as_cameras_conectarem(self):
        m = self.novo(None, None)
        todas = {"CAM1", "CAM2"}
        self.assertEqual(m.atualizar_ativas(self.CAMS, todas, 100.0 + m.SEM_SINAL - 1, 100.0), todas)
        self.assertEqual(m.atualizar_ativas(self.CAMS, todas, 100.0 + m.SEM_SINAL + 1, 100.0), set())

    def test_reinicio_planejado_renova_o_prazo(self):
        m = self.novo(1000.0, 1000.0)
        m.estado["CAM1"]["reinicio"] = 1050.0  # ffmpeg reiniciado por mudança de layout
        self.assertEqual(m.atualizar_ativas(self.CAMS, {"CAM1"}, 1000.0 + m.SEM_SINAL + 30, 0.0), {"CAM1"})

    def test_todas_offline_mostra_todas(self):
        m = self.novo(1.0, 1.0)
        self.assertEqual([c["id"] for c in m.cameras_na_tela(self.CAMS, set())], ["CAM1", "CAM2"])
        self.assertEqual([c["id"] for c in m.cameras_na_tela(self.CAMS, {"CAM2"})], ["CAM2"])

    def test_mudar_tamanho_pede_reinicio_do_ffmpeg(self):
        m = self.novo(1.0, 1.0)
        m.ajustar_tamanho(CAM, (587, 330))  # ffmpeg ainda não subiu (tam None): sem reinício
        self.assertFalse(m.estado["CAM1"].get("reiniciar"))
        m.estado["CAM1"]["tam"] = (587, 330)
        m.ajustar_tamanho(CAM, (587, 330))
        self.assertFalse(m.estado["CAM1"].get("reiniciar"))
        m.ajustar_tamanho(CAM, (1174, 576))
        self.assertTrue(m.estado["CAM1"]["reiniciar"])
        self.assertEqual(m.tamanho["CAM1"], (1174, 576))

    def test_celula_adapta_foto_de_tamanho_anterior(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as pasta:
            m = carregar({"PAINEL_CONFIG": "/nao/existe"})
            m.PASTA = pasta
            Image.new("RGB", (1174, 576), (10, 200, 10)).save(f"{pasta}/CAM1.jpg")
            cache = {}
            img, mt = m.carregar_celula(CAM, 587, 330, cache)  # célula menor que a foto
            self.assertEqual(img.size, (587, 330))
            img2, mt2 = m.carregar_celula(CAM, 1174, 576, cache)  # célula maior, mesma foto
            self.assertEqual(img2.size, (1174, 576))
            self.assertEqual(mt, mt2)


class TestGravacaoIntervalo(unittest.TestCase):
    def test_respeita_o_intervalo_entre_fotos(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryDirectory() as grav:
            m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": grav})
            m.PASTA, m.MIN_LIVRE_GB = pasta, 0
            criar(f"{pasta}/CAM1.full.jpg")
            with mock.patch.object(m, "relogio_sincronizado", return_value=True), \
                    mock.patch.object(m.shutil, "copyfile", wraps=m.shutil.copyfile) as cp:
                m.gravar(CAM)
                m.gravar(CAM)  # dentro do intervalo: não grava
                self.assertEqual(cp.call_count, 1)
                m._ultima_gravacao["CAM1"] -= m.GRAVAR_INTERVALO + 1  # intervalo vencido
                m.gravar(CAM)
                self.assertEqual(cp.call_count, 2)

    def test_nao_grava_com_relogio_nao_sincronizado(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryDirectory() as grav:
            m = carregar({"PAINEL_CONFIG": "/nao/existe", "PAINEL_GRAVAR_DIR": grav})
            m.PASTA = pasta
            criar(f"{pasta}/CAM1.full.jpg")
            with mock.patch.object(m, "relogio_sincronizado", return_value=False):
                m.gravar(CAM)
            self.assertEqual(os.listdir(grav), [])


if __name__ == "__main__":
    unittest.main()
