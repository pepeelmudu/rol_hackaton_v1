import random
from app.game.character import Personaje


def test_generar_personaje_valido():
    p = Personaje.generar("Mara", "Hacker", rng=random.Random(7))
    # 8 características, escala 0-99
    assert set(p.caracteristicas) == {"FUE", "CON", "TAM", "DES", "APA", "INT", "POD", "EDU"}
    assert all(0 <= v <= 99 for v in p.caracteristicas.values())
    # derivadas coherentes
    assert p.pv_max == (p.caracteristicas["CON"] + p.caracteristicas["TAM"]) // 10
    assert p.pm_max == p.caracteristicas["POD"] // 5
    assert p.pv == p.pv_max and p.pm == p.pm_max
    assert p.cordura == p.caracteristicas["POD"]
    assert p.habilidades["Esquivar"] == p.caracteristicas["DES"] // 2


def test_estado_vivo_y_cordura():
    p = Personaje.generar(rng=random.Random(1))
    p.pv = 3
    p.modificar_pv(-5)
    assert p.pv == 0 and not p.vivo
    p.cordura = 2
    p.modificar_cordura(-10)
    assert p.cordura == 0 and p.loco


def test_estados_y_penalizacion():
    p = Personaje.generar(rng=random.Random(2))
    p.pv_max = 10; p.pv = 4                 # herido (<= mitad)
    assert p.herido and p.penalizacion_tiradas() >= 10
    p.aterrado = True
    assert p.penalizacion_tiradas() >= 25   # herido + aterrado
    p.pv = 0
    assert not p.vivo
    p.cordura = 0
    assert p.loco


def test_serializacion_roundtrip():
    p = Personaje.generar("Neo", "Investigador", rng=random.Random(3))
    p.inventario.append("portátil")
    d = p.to_dict()
    p2 = Personaje.from_dict(d)
    assert p2.nombre == "Neo" and p2.inventario == ["portátil"]
    assert p2.caracteristicas == p.caracteristicas
