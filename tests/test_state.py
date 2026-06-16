import random
from app.game.state import Sesion, EstadoPartida
from app.game.character import Personaje
from app.llm import tools as game_tools


def test_log_editar_borrar():
    s = Sesion(tema="hackers")
    e1 = s.add_log("jugador", "Abro la puerta")
    s.add_log("master", "La puerta cede...")
    assert len(s.log) == 2
    assert s.editar_log(e1.id, "Fuerzo la puerta")
    assert s.log[0].texto == "Fuerzo la puerta"
    assert s.borrar_log(e1.id)
    assert len(s.log) == 1


def test_player_dict_oculta_notas_director():
    s = Sesion(tema="cripto-secta")
    s.notas_director = {"capas": [{"nombre": "verdad", "secreto": "spoiler"}]}
    pub = s.to_player_dict()
    assert "notas_director" not in pub
    assert "notas_director" in s.to_dict()   # la persistencia sí las guarda


def test_roundtrip_con_personaje():
    s = Sesion(tema="x", estado=EstadoPartida.JUGANDO)
    s.personaje = Personaje.generar(rng=random.Random(5))
    d = s.to_dict()
    s2 = Sesion.from_dict(d)
    assert s2.estado is EstadoPartida.JUGANDO
    assert s2.personaje.nombre == s.personaje.nombre


def test_dispatch_tirada_y_estado():
    s = Sesion(tema="x")
    s.personaje = Personaje.generar(rng=random.Random(2))
    s.personaje.habilidades["Hackeo"] = 70
    r = game_tools.dispatch(s, "tirar_habilidad",
                            {"habilidad": "Hackeo", "motivo": "forzar el firewall"},
                            rng=random.Random(0))
    assert r["objetivo"] == 70 and "nivel" in r

    pv0 = s.personaje.pv
    game_tools.dispatch(s, "modificar_pv", {"delta": -2, "motivo": "trampa"})
    assert s.personaje.pv == max(0, pv0 - 2)

    game_tools.dispatch(s, "revelar_pista", {"pista": "una USB ensangrentada"})
    assert s.pistas_reveladas == ["una USB ensangrentada"]
