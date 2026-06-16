import random
from app.game.dice import skill_check, Exito, roll_dice


def test_critico_en_1():
    t = skill_check(50, dado=1)
    assert t.nivel is Exito.CRITICO and t.exito


def test_exito_extremo():
    # objetivo 50 → extremo si dado <= 10
    assert skill_check(50, dado=10).nivel is Exito.EXTREMO
    assert skill_check(50, dado=11).nivel is Exito.DIFICIL


def test_exito_dificil_y_normal():
    assert skill_check(50, dado=25).nivel is Exito.DIFICIL   # <= 25
    assert skill_check(50, dado=26).nivel is Exito.NORMAL    # <= 50
    assert skill_check(50, dado=50).nivel is Exito.NORMAL


def test_fallo_normal():
    t = skill_check(50, dado=80)
    assert t.nivel is Exito.FALLO and not t.exito


def test_pifia_habilidad_baja():
    # habilidad < 50 → pifia con 96-100
    assert skill_check(30, dado=96).nivel is Exito.PIFIA
    assert skill_check(30, dado=95).nivel is Exito.FALLO


def test_pifia_habilidad_alta():
    # habilidad >= 50 → pifia solo con 100
    assert skill_check(70, dado=100).nivel is Exito.PIFIA
    assert skill_check(70, dado=99).nivel is Exito.FALLO


def test_distribucion_basica():
    rng = random.Random(42)
    resultados = [skill_check(50, rng=rng) for _ in range(2000)]
    exitos = sum(1 for r in resultados if r.exito)
    # ~50% de éxito con objetivo 50 (margen amplio)
    assert 0.40 < exitos / len(resultados) < 0.60


def test_roll_dice_rango():
    rng = random.Random(1)
    for _ in range(100):
        v = roll_dice(3, 6, 0, rng)
        assert 3 <= v <= 18
