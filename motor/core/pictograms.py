"""Pictogramas vectoriales para señalética, comercio y decoración."""

from functools import lru_cache, partial
import math

from shapely import affinity, from_wkt
from shapely.geometry import Polygon

from core.figuras import _C, _P, _R, _S, _U, _perfil_curvo, cafeteria, fuego
from core.geometria import _poligonos
from core.pictogram_library import MOTIVOS


def _O(x, y, rx, ry, giro=0.0):
    """Cápsula de radios rx y ry, con dos semicírculos y dos rectas."""
    r, m = min(rx, ry), max(rx, ry) - min(rx, ry)
    if m < 1e-9:
        return _C(x, y, r)
    a = math.radians(giro + (90 if ry > rx else 0))
    return _S([(x - m * math.cos(a), y - m * math.sin(a)), (x + m * math.cos(a), y + m * math.sin(a))], 2 * r)


def _arco_pts(cx, cy, r, a0, a1, n=48):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _mover(g, dx=0.0, dy=0.0, k=1.0, giro=0.0, centro=(50, 50)):
    if giro:
        g = affinity.rotate(g, giro, origin=centro)
    if k != 1.0:
        g = affinity.scale(g, k, k, origin=centro)
    return affinity.translate(g, dx, dy)


def _flecha(cola, punta, w, largo_cab, ancho_cab):
    """Flecha de hombros y extremos redondeados entre dos puntos."""
    dx, dy = punta[0] - cola[0], punta[1] - cola[1]
    L = math.hypot(dx, dy)
    hombro = L - largo_cab
    perfil = Polygon(((0, -w / 2), (hombro, -w / 2), (hombro, -ancho_cab / 2), (L, 0),
                      (hombro, ancho_cab / 2), (hombro, w / 2), (0, w / 2)))
    radio = w / 5
    perfil = perfil.buffer(-radio, join_style=2).buffer(radio, quad_segs=12)
    return affinity.translate(affinity.rotate(perfil, math.atan2(dy, dx), origin=(0, 0), use_radians=True), *cola)


def _figura(falda=False):
    cuerpo = _perfil_curvo("""
        M 49 27 C 59 27 68 31 70 40 L 74 53 C 75 57 69 60 66 55 L 61 43
        C 60 48 62 56 64 61 L 68 71 L 59 71 L 59 91 C 59 96 52 96 52 91
        L 52 71 L 47 71 L 47 91 C 47 96 40 96 40 91 L 40 71 L 31 71
        L 37 55 C 39 51 39 47 39 43 L 34 55 C 31 60 26 57 27 53
        L 31 39 C 33 31 41 27 49 27 Z
    """ if falda else """
        M 50 27 C 61 27 70 31 72 39 L 75 58 C 75 63 68 63 67 59 L 63 44
        L 62 90 C 62 96 53 96 53 90 L 52 67 C 52 64 48 64 48 67
        L 47 90 C 47 96 38 96 38 90 L 37 44 L 33 59 C 32 63 25 63 25 58
        L 28 39 C 30 31 39 27 50 27 Z
    """)
    return _U(_C(50, 86, 8.5), cuerpo)


def _hombre():
    return _figura()


def _mujer():
    return _figura(falda=True)


def _caminante():
    perfil = _perfil_curvo("""
        M 55 27 C 61 25 65 29 67 34 L 72 45 L 82 49 C 86 51 83 57 79 55
        L 67 52 C 64 50 62 46 60 43 L 55 57 C 62 63 67 72 68 81 L 69 89
        C 69 95 61 96 60 90 L 57 79 C 56 74 51 70 47 67
        L 40 81 C 36 87 31 92 26 94 C 21 96 17 91 21 87 L 31 75
        C 33 72 34 67 36 61 L 46 38 L 38 45 L 34 55 C 32 60 26 58 27 53
        L 32 40 C 34 36 45 28 55 27 Z
    """)
    return _U(_C(64, 85, 8), perfil)


def _prohibido(motivo, escala=0.72):
    marco = _C(50, 50, 48).difference(_C(50, 50, 40))
    barra = _S([(23, 77), (77, 23)], 8.5)
    figura = affinity.scale(motivo, escala, escala, origin=(50, 50)).intersection(_C(50, 50, 34))
    figura = figura.difference(barra.buffer(4.5)).buffer(-1.5).buffer(1.5)
    return _U(marco, barra, *[p for p in _poligonos(figura) if p.area >= 14])


def _triangulo(f):
    borde = _P([(50, 98), (4, 15), (96, 15)], 7)
    return _U(borde.difference(borde.buffer(-6.5)), f)


def _i_hombre_mujer():
    return _U(_mover(_hombre(), dx=-27, k=.88), _mover(_mujer(), dx=27, k=.88),
              _R(48, 12, 52, 90, 2))


def _i_accesible():
    rueda = _S(_arco_pts(39, 31, 22, 105, 347), 7)
    persona = _perfil_curvo("""
        M 46 28 C 51 27 55 30 56 35 L 58 42 C 61 46 66 46 73 46
        C 78 46 78 53 74 54 L 57 54 L 58 59 L 71 59 C 78 59 80 63 82 69
        L 87 80 L 91 81 C 96 82 95 88 90 88 L 84 87 C 79 86 78 81 76 77
        L 71 67 L 51 67 C 46 67 43 64 43 59 L 39 37 C 38 33 42 29 46 28 Z
    """)
    return _U(_C(46, 84, 8), rueda, persona)


def _i_cambiador():
    adulto = _perfil_curvo("""
        M 24 28 C 29 28 33 30 37 35 L 48 47 L 57 46 C 63 46 64 52 59 54
        L 46 56 C 42 54 37 49 33 45 C 29 51 30 57 32 64 L 37 87
        C 38 93 31 95 29 90 L 22 68 L 21 89 C 21 95 13 95 13 89
        L 13 66 C 13 53 14 41 18 34 C 20 31 21 29 24 28 Z
    """)
    bebe = _U(_C(69, 57, 6), _O(81, 49, 8, 5, -11))
    mesa = _U(_R(46, 35, 94, 42, 3.5), _R(67, 13, 74, 37, 3), _R(54, 9, 87, 16, 3.5))
    return _U(_C(28, 85, 8), adulto, bebe, mesa)


def _i_estacionamiento():
    letra = _perfil_curvo("""
        M 28 13 L 53 13 C 70 13 80 22 80 37 C 80 52 69 62 54 62
        L 40 62 L 40 85 C 40 91 24 91 24 85 L 24 18 C 24 15 25 13 28 13 Z
    """)
    return letra.difference(_R(40, 52, 65, 74, 8))


def _i_estacionar():
    return _prohibido(_i_estacionamiento())


def _i_fumar():
    humo = _perfil_curvo("""
        M 69 43 C 83 38 77 32 70 28 C 63 24 61 16 66 13
        C 69 21 76 21 80 26 C 88 34 84 45 73 48 Z
    """)
    cigarrillo = _U(_R(13, 42, 62, 51, 3), _R(67, 42, 80, 51, 3))
    return _prohibido(_U(cigarrillo, humo), 1)


def _i_paso():
    return _prohibido(_caminante())


def _pata():
    palma = _perfil_curvo("""
        M 49 48 C 61 48 63 56 72 64 C 82 72 83 83 75 88
        C 65 94 56 83 49 83 C 41 83 33 94 24 88
        C 15 81 21 70 32 63 C 41 56 39 48 49 48 Z
    """)
    dedos = [affinity.rotate(affinity.scale(_C(x, y, 7), 1, alto, origin=(x, y)), angulo, origin=(x, y))
             for x, y, alto, angulo in ((20, 55, 1.38, 28), (38, 76, 1.52, 13),
                                       (62, 77, 1.5, -14), (80, 57, 1.4, -27))]
    return _U(palma, *dedos)


def _i_no_mascotas():
    return _prohibido(_pata())


def _corriendo():
    perfil = _perfil_curvo("""
        M 43 36 C 48 32 53 34 57 39 L 62 44 L 69 37 C 73 33 77 37 75 41
        L 66 53 C 62 57 59 54 54 50 L 47 59 L 56 64 C 60 66 65 74 68 82
        C 70 87 64 90 61 85 L 52 74 L 41 69 C 33 81 26 83 14 79
        C 9 77 11 71 16 72 L 25 73 L 34 63 C 34 58 37 51 42 45
        L 33 46 L 24 54 C 20 58 16 53 19 49 L 29 39 C 32 36 37 36 43 36 Z
    """)
    return _U(_C(54, 77, 7), perfil)


def _i_salida():
    puerta = _perfil_curvo("""
        M 71 10 L 91 10 C 95 10 97 12 97 16 L 97 87 C 97 91 94 93 91 93
        L 72 93 C 68 93 68 86 72 86 L 89 86 L 89 17 L 71 17 C 67 17 67 10 71 10 Z
    """)
    return _U(affinity.translate(affinity.scale(_corriendo(), .88, .88, origin=(0, 50)), 2), puerta)


def _flecha_redondeada(a=(10, 50), b=(90, 50)):
    return _flecha(a, b, 13, 25, 38)


def _i_flecha():
    return _flecha_redondeada()


def _i_flecha_45():
    return _flecha_redondeada((22, 22), (78, 78))


def _i_flecha_curva():
    return _perfil_curvo("""
        M 14 79 L 14 61 C 14 41 28 31 47 31 L 62 31 L 62 22
        C 62 18 66 17 69 19 L 91 34 C 94 36 94 39 91 41 L 69 56
        C 66 58 62 57 62 53 L 62 44 L 47 44 C 34 44 27 50 27 62
        L 27 79 C 27 87 14 87 14 79 Z
    """)


def _i_extintor():
    tubo = _perfil_curvo("""
        M 56 27 C 75 24 85 35 85 50 L 85 57 C 85 61 78 61 78 57
        L 78 50 C 78 38 70 33 56 34 Z
    """)
    tanque = _perfil_curvo("""
        M 34 32 L 34 24 L 43 24 L 43 35 C 51 37 58 42 58 51
        L 58 82 C 58 88 52 91 45 91 L 30 91 C 23 91 18 87 18 82
        L 18 51 C 18 42 25 36 34 32 Z
    """)
    return _U(tanque, tubo, _S([(27, 77), (44, 77), (57, 84)], 7),
              _S([(35, 73), (56, 73)], 6))


def _i_primeros_auxilios():
    return _perfil_curvo("""
        M 44 12 L 56 12 C 60 12 62 14 62 18 L 62 37 L 81 37
        C 85 37 88 40 88 44 L 88 56 C 88 60 85 63 81 63
        L 62 63 L 62 82 C 62 86 60 88 56 88 L 44 88 C 40 88 37 86 37 82
        L 37 63 L 19 63 C 15 63 12 60 12 56 L 12 44 C 12 40 15 37 19 37
        L 37 37 L 37 18 C 37 14 40 12 44 12 Z
    """)


def _i_reunion():
    persona = _mover(_hombre(), k=.51)
    flechas = [_flecha(a, b, 7, 10, 16) for a, b in (((6, 93), (26, 73)), ((94, 93), (74, 73)),
                                                     ((6, 7), (26, 27)), ((94, 7), (74, 27)))]
    return _U(affinity.translate(persona, -15), affinity.translate(persona, 15), *flechas)


def _i_electrico():
    rayo = _P([(52, 68), (44, 50), (56, 50), (47, 31), (67, 55), (55, 55), (63, 68)], 1.1)
    return _triangulo(rayo)


def _i_atencion():
    marca = _perfil_curvo("""
        M 49 32 C 54 32 55 36 54 40 L 53 51 C 53 56 47 56 47 51
        L 45 40 C 45 36 46 32 49 32 Z
    """)
    return _triangulo(_U(marca, _C(50, 34, 4)))


def _i_bar():
    copa = _perfil_curvo("""
        M 12 26 C 10 23 12 19 16 19 L 84 19 C 88 19 90 23 88 26
        C 78 39 68 48 56 55 C 53 57 54 61 54 65 L 54 75
        C 54 79 59 81 67 82 C 72 83 74 85 74 87 C 73 90 27 90 26 87
        C 26 84 29 83 34 82 C 42 80 46 79 46 75 L 46 65 C 46 61 46 57 43 55
        C 30 48 21 38 12 26 Z
    """)
    return copa.difference(_R(26, 62, 74, 68, 3))


def _i_cerveza():
    vaso = _perfil_curvo("""
        M 21 36 C 17 29 23 22 30 22 C 35 13 49 14 53 22
        C 61 18 69 23 69 31 L 66 78 C 65 86 58 90 51 90
        L 34 90 C 26 90 23 86 23 79 Z
    """)
    asa = _R(59, 35, 92, 67, 13).difference(_R(66, 42, 85, 60, 8))
    return _U(vaso, asa).difference(_U(_R(34, 23, 40, 55, 3), _R(49, 23, 55, 55, 3)))


def _i_restaurante():
    tenedor = _perfil_curvo("""
        M 19 16 C 19 12 25 12 25 16 L 25 36 C 25 40 30 40 30 36 L 30 16
        C 30 12 36 12 36 16 L 36 36 C 36 40 41 40 41 36 L 41 16
        C 41 12 47 12 47 16 L 47 39 C 47 48 42 52 38 54 L 38 85
        C 38 92 28 92 28 85 L 28 54 C 22 51 19 45 19 39 Z
    """)
    cuchillo = _perfil_curvo("""
        M 65 14 C 78 17 83 34 83 51 C 83 55 80 57 75 57 L 75 85
        C 75 92 65 92 65 85 Z
    """)
    return _U(tenedor, cuchillo)


def _i_parrilla():
    fuente = _perfil_curvo("""
        M 12 48 C 23 45 77 45 88 48 C 91 49 90 54 88 59
        C 82 74 61 81 50 81 C 33 81 20 74 13 61 C 10 55 8 50 12 48 Z
    """)
    calor = _perfil_curvo("""
        M 33 40 C 24 35 23 29 27 23 C 31 19 34 15 32 10
        C 41 14 41 21 36 26 C 31 31 34 34 38 37 Z
    """)
    return _U(fuente, _S([(36, 27), (26, 11)], 7), _S([(64, 27), (74, 11)], 7),
              calor, affinity.translate(calor, 20, 4), affinity.translate(calor, 40))


def _i_wifi():
    ondas = (_S(_arco_pts(50, 18, radio, 46, 134), grosor)
             for radio, grosor in ((22, 7), (39, 7.8), (57, 8.5)))
    return _U(_C(50, 20, 5.8), *ondas)


def _i_escalera():
    escalones = _perfil_curvo("""
        M 10 83 L 28 83 L 28 74 C 28 72 30 70 32 70 L 49 70 L 49 61
        C 49 59 51 57 53 57 L 70 57 L 70 48 C 70 46 72 44 74 44
        L 92 44 C 95 44 95 51 92 51 L 78 51 L 78 90 L 10 90 C 5 90 5 83 10 83 Z
    """)
    cuerpo = _perfil_curvo("""
        M 48 22 C 53 19 60 22 63 27 L 67 31 L 75 27 C 79 25 82 31 78 33
        L 68 39 C 63 41 60 35 57 32 L 53 42 L 63 44 C 68 45 69 49 65 52 L 58 58
        C 54 61 50 58 52 54 L 55 50 L 44 50 L 38 64 C 36 69 29 68 29 63
        L 34 49 L 40 34 L 34 42 L 25 48 C 21 51 18 45 22 42 L 29 36 C 35 27 40 24 48 22 Z
    """)
    persona = _U(_C(57, 88, 7), cuerpo)
    return _U(escalones, persona)


def _i_ascensor():
    borde = _R(34, 10, 91, 91, 8).difference(_R(41, 17, 84, 84, 4))
    persona = _mover(_hombre(), dx=12.5, k=.62)
    return _U(borde, persona, _flecha((18, 57), (18, 78), 5, 11, 17),
              _flecha((18, 43), (18, 22), 5, 11, 17))


def _golfista():
    cuerpo = _perfil_curvo("""
        M 52 23 C 57 20 65 22 67 28 C 70 35 65 39 68 45
        C 70 50 75 54 80 57 C 84 60 81 66 77 65
        C 67 61 61 54 58 47 C 56 43 56 39 55 36
        C 51 43 46 48 45 54 C 44 59 49 65 49 72 L 49 86
        C 49 90 51 92 56 93 C 59 94 60 97 56 98 L 44 98
        C 40 98 38 96 38 92 L 38 76 C 38 71 35 67 32 64
        C 29 72 26 79 21 85 C 18 89 16 91 17 93 L 23 95
        C 26 96 23 99 19 99 L 9 97 C 5 96 5 93 8 90
        C 14 81 17 75 19 68 C 22 59 22 52 25 46
        C 31 37 43 34 52 23 Z
    """)
    cabeza = _perfil_curvo("""
        M 59 26 C 64 22 65 17 64 13 C 62 8 66 4 71 3
        C 77 2 82 6 83 11 L 88 15 C 91 18 88 19 85 18 L 80 17
        C 81 21 78 24 75 24 C 71 23 68 24 65 29 Z
    """)
    manga = _perfil_curvo("""
        M 53 31 C 57 34 61 35 64 34 L 65 38 C 62 39 57 38 53 36 Z
    """)
    costura = _perfil_curvo("""
        M 29 49 C 35 49 42 51 47 54 L 46 58 C 40 55 35 53 29 53 Z
    """)
    pliegue = _perfil_curvo("""
        M 41 68 C 44 72 46 76 51 79 L 51 83
        C 46 82 42 76 39 70 C 38 68 39 66 41 68 Z
    """)
    palo = _S([(78, 38), (101, 8)], 3.6)
    cesped_izq = _perfil_curvo("""
        M 3 97 C 11 96 20 96 27 96 C 30 96 30 100 27 100
        L 4 101 C 1 101 0 98 3 97 Z
    """)
    cesped_der = _perfil_curvo("""
        M 36 97 C 54 95 67 96 79 97 L 108 97
        C 111 97 111 100 108 100 L 36 101 C 33 101 33 97 36 97 Z
    """)
    return _U(cuerpo.difference(_U(manga, costura, pliegue)), cabeza, palo,
              _O(101, 6.8, 5.1, 2.2, 10), _C(113, 10.8, 3.7), cesped_izq, cesped_der)


def _estrella():
    angles = (i * math.pi / 5 for i in range(10))
    return _P([(math.sin(angle) * radius, math.cos(angle) * radius)
               for angle, radius in zip(angles, (45, 23) * 5)], 2.6)


def _informacion():
    letra = _perfil_curvo("""
        M 37 36 L 55 31 C 58 30 60 32 60 36 L 60 72 C 60 77 62 79 68 79
        C 72 79 72 87 68 87 L 33 87 C 28 87 28 79 33 79 C 40 79 42 77 42 72
        L 42 48 C 42 44 41 43 37 44 C 32 45 31 37 37 36 Z
    """)
    return _U(_C(51, 85, 8), letra)


def _tarjeta():
    fondo = _R(6, 23, 94, 77, 10)
    banda = _R(12, 57, 88, 66, 4)
    chip = _R(17, 35, 34, 48, 4)
    numeros = _U(_R(52, 37, 65, 42, 2.5), _R(70, 37, 83, 42, 2.5))
    return fondo.difference(_U(banda, chip, numeros))


def _residuos():
    cuerpo = _perfil_curvo("""
        M 22 38 C 35 37 65 37 78 38 L 72 81 C 71 89 65 92 60 92
        L 40 92 C 35 92 29 89 28 81 Z
    """)
    tapa = _perfil_curvo("""
        M 17 23 C 28 22 32 22 36 21 L 39 15 C 42 9 58 9 61 15
        L 64 21 C 68 22 72 22 83 23 C 88 23 89 31 83 31
        C 64 32 36 32 17 31 C 11 31 12 23 17 23 Z
    """)
    ranuras = _U(_S([(38, 52), (41, 22)], 5.5), _S([(62, 52), (59, 22)], 5.5))
    return _U(cuerpo.difference(ranuras), tapa)


def _bicicleta():
    ruedas = [_C(x, 28, 18).difference(_C(x, 28, 13)) for x in (21, 79)]
    cuadro = _U(_S([(21, 28), (39, 53), (62, 51), (47, 28), (21, 28)], 5.8),
                _S([(47, 28), (39, 53), (36, 62)], 5), _C(47, 28, 5))
    asiento = _O(36, 63, 8.5, 2.8, -7)
    horquilla = _perfil_curvo("""
        M 81 74 C 79 76 77 76 76 73 L 59 40 C 55 33 58 30 62 28
        C 66 26 68 25 72 27 C 76 29 73 34 69 33 C 64 32 62 34 64 37 Z
    """)
    return _U(*ruedas, cuadro, asiento, horquilla)


def _auto():
    carroceria = _perfil_curvo("""
        M 11 54 C 12 47 19 44 22 39 L 28 25 C 30 20 35 18 42 18
        L 58 18 C 65 18 70 20 72 25 L 78 39 C 81 44 88 47 89 54
        L 90 71 C 90 76 86 79 81 79 L 81 84 C 81 90 71 90 71 84
        L 71 79 C 56 80 42 80 29 79 L 29 84 C 29 90 19 90 19 84 L 19 79
        C 14 79 10 76 10 71 Z
    """)
    vidrio = _perfil_curvo("""
        M 30 39 L 35 28 C 36 26 39 25 43 25 L 57 25 C 61 25 64 26 65 28
        L 70 39 C 71 41 70 43 67 43 L 33 43 C 30 43 29 41 30 39 Z
    """)
    luces = _U(_O(25, 45, 7.8, 4, -11), _O(75, 45, 7.8, 4, 11), _R(39, 28, 61, 32, 2))
    return carroceria.difference(_U(vidrio, luces))


def _camara():
    carcasa = _perfil_curvo("""
        M 10 27 C 10 24 13 23 17 24 L 84 36 C 90 37 92 41 90 45
        L 84 59 C 82 64 79 65 75 64 L 12 52 C 7 51 6 47 7 43 Z
    """)
    lente = _perfil_curvo("""
        M 88 46 L 96 46 C 98 46 99 48 98 51 L 94 62 C 93 65 90 66 88 65
        L 82 61 Z
    """)
    soporte = _perfil_curvo("""
        M 45 57 C 50 57 53 59 52 64 L 48 75 C 46 80 42 82 35 82 L 17 82
        L 17 88 C 17 93 9 93 9 88 L 9 69 C 9 64 17 64 17 69 L 17 74
        L 35 74 C 38 74 40 72 41 68 Z
    """)
    return _U(carcasa.difference(_S([(19, 61), (61, 53)], 5)), lente, soporte)


def _frio():
    rama = _U(_S([(50, 43), (50, 62)], 4), _S([(44, 59), (50, 54), (56, 59)], 3.3))
    return _triangulo(_U(*(affinity.rotate(rama, 60 * i, origin=(50, 43)) for i in range(6))))


def _combustible():
    cuerpo = _perfil_curvo("""
        M 15 83 L 15 26 C 15 16 22 13 31 13 L 44 13
        C 53 13 60 16 60 26 L 60 83 L 65 83 C 70 83 70 91 65 91
        L 10 91 C 5 91 5 83 10 83 Z
    """)
    manguera = _perfil_curvo("""
        M 58 50 L 65 50 C 70 50 72 55 72 61 L 72 72 C 72 84 89 84 89 72
        L 89 39 C 89 33 85 26 81 21 L 75 26 C 78 30 82 36 82 41 L 82 72
        C 82 74 79 75 79 72 L 79 61 C 79 51 74 43 65 43 L 58 43 Z
    """)
    return _U(cuerpo.difference(_U(_R(24, 55, 51, 76, 5), _R(29, 43, 46, 48, 2.5))), manguera)


def _pasto():
    return _perfil_curvo("""
        M 3 96 L 12 96 C 10 94 7 93 6 91 C 11 90 15 92 18 95
        C 17 91 18 88 20 87 C 21 90 22 93 23 95
        C 26 93 29 92 34 92 C 32 94 30 95 28 96 L 42 96
        C 45 96 46 100 42 100 L 3 100 C 0 100 0 96 3 96 Z
    """)


def _parque():
    arbol = _perfil_curvo("""
        M 8 55 C 3 55 1 51 5 48 C 1 44 4 39 9 39 C 7 35 10 32 14 32
        C 9 28 12 23 18 24 C 16 18 21 14 26 16 C 24 11 30 9 34 12
        C 34 7 39 5 43 9 C 44 3 51 3 53 8 C 57 4 62 8 61 13
        C 67 10 72 14 69 19 C 76 17 80 22 76 27 C 82 27 84 33 79 36
        C 85 35 91 40 87 45 C 92 48 89 53 84 53 C 87 57 83 61 78 59
        C 76 65 69 64 65 61 C 63 65 57 66 53 63 C 51 67 47 70 44 72
        C 43 78 43 86 46 91 L 53 95 C 54 98 48 99 44 98 L 34 98
        C 30 98 29 96 33 94 C 36 90 36 84 36 79 C 36 72 29 66 26 64
        C 20 65 17 61 18 58 C 12 62 8 60 8 55 Z
    """)
    ramas = _U(_perfil_curvo("""
        M 19 53 C 25 56 31 60 36 66 C 36 61 34 57 30 52
        C 28 48 31 46 34 49 C 38 52 40 56 42 61
        C 44 60 46 57 47 53 C 48 50 51 51 51 54
        C 50 61 45 65 44 72 L 47 76 L 42 78
        C 40 73 37 72 35 69
        C 31 64 24 60 19 56 C 17 55 17 53 19 53 Z
    """), _perfil_curvo("""
        M 42 69 C 51 65 55 61 61 55 C 64 51 70 50 75 49
        C 79 49 79 52 75 53 C 68 55 65 58 61 61
        C 56 65 50 69 45 76 L 41 74 Z
    """))
    claros = _U(_perfil_curvo("""
        M 29 7 C 36 10 41 15 43 19 C 45 23 42 25 39 22
        C 36 19 32 16 28 14 Z
    """), _perfil_curvo("""
        M 73 17 C 68 20 63 23 60 27 C 58 30 61 32 64 29
        C 69 25 73 23 77 22 Z
    """))
    # Las aberturas entre tablas salen por lados opuestos para conservarlas en el calado.
    banco = _U(_R(107, 37, 164, 42, 2.5), _R(107, 28, 164, 33, 2.5),
               _R(103, 19, 169, 24, 2.5), _S([(111, 5), (115, 32)], 5),
               _S([(160, 5), (158, 22)], 5), _S([(157, 29), (156, 41)], 5))
    pasto = _pasto()
    return _U(arbol.difference(_U(ramas, claros)), affinity.translate(pasto, 5),
              banco, affinity.translate(pasto, 122))


def _regalo():
    lazo = _perfil_curvo("""
        M 51 35 C 33 38 19 31 19 21 C 19 14 23 11 30 11
        C 40 11 49 23 55 32 C 56 34 54 35 51 35 Z
    """)
    lazo = lazo.difference(_O(31, 78, 7, 4.7, -25))
    caja = _U(_R(14, 52, 86, 64, 5), _R(20, 13, 80, 51, 6))
    return _U(caja.difference(_R(46, 12, 54, 65, 3)), lazo,
              affinity.scale(lazo, xfact=-1, origin=(50, 50)))


def _bolsa():
    cuerpo = _perfil_curvo("""
        M 25 35 C 42 37 59 37 75 35 C 78 35 80 36 81 40
        L 86 82 C 87 87 83 90 77 90 L 22 90 C 16 90 13 87 14 82
        L 19 40 C 20 36 22 35 25 35 Z
    """)
    asa = _S(_arco_pts(50, 64, 17, 0, 180), 6)
    return _U(cuerpo, asa).difference(_R(31, 44, 69, 48.8, 2.4))


def _etiqueta():
    cuerpo = _perfil_curvo("""
        M 7 53 C 5 51 5 48 8 45 L 28 27 C 30 25 34 24 38 24
        L 87 24 C 93 24 96 29 96 34 L 96 65 C 96 72 92 76 86 76
        L 38 76 C 34 76 31 75 28 73 Z
    """)
    return cuerpo.difference(_U(_C(29, 50, 6.5), _R(49, 47, 82, 53, 3)))


def _colectivo():
    frente = _perfil_curvo("""
        M 18 34 C 18 19 26 13 40 12 L 60 12 C 74 13 82 19 82 34
        L 82 75 C 82 81 79 84 75 85 L 75 88 C 75 94 65 94 65 88
        L 65 85 L 35 85 L 35 88 C 35 94 25 94 25 88 L 25 85
        C 21 84 18 81 18 75 Z
    """)
    ventanas = _U(_R(27, 44, 47, 71, 5), _R(53, 44, 73, 71, 5))
    luces = _U(_O(29, 30, 5.8, 3.8), _O(71, 30, 5.8, 3.8), _R(40, 20, 60, 24.8, 2.4))
    return frente.difference(_U(ventanas, luces))


def _escalera_mecanica():
    escalera = _perfil_curvo("""
        M 11 69 L 27 69 C 32 69 34 67 37 64 L 64 36 C 67 33 72 31 79 31
        L 90 31 C 99 31 99 44 90 44 L 79 44 C 75 44 74 46 72 48 L 46 75
        C 40 81 35 83 27 83 L 11 83 C 2 83 2 69 11 69 Z
    """)
    cuerpo = _perfil_curvo("""
        M 37 31 C 43 31 49 35 51 39 L 56 39 C 61 39 61 45 56 46
        L 48 46 L 44 42 L 42 55 L 43 62 C 44 66 38 69 35 65 L 34 61
        C 34 67 27 68 26 63 L 28 47 C 29 40 31 32 37 31 Z
    """)
    return _U(escalera, cuerpo, _C(40, 81, 7))


def _sobre():
    envelope = _R(7, 22, 93, 78, 9)
    flap = _perfil_curvo("""
        M 3 26 C 20 30 38 47 48 51 C 50 52 51 52 53 51
        C 63 46 81 30 97 26 L 98 32 C 83 36 67 52 56 57
        C 52 59 48 59 44 57 C 33 52 17 36 2 32 Z
    """)
    seam = _perfil_curvo("""
        M 6 70 C 14 64 22 59 30 54 C 33 53 36 56 33 59
        C 24 65 16 70 9 76 L 4 76 Z
    """)
    return envelope.difference(_U(flap, seam, affinity.scale(seam, xfact=-1, origin=(50, 50))))


def _poste_barberia():
    body = _R(30, 17, 70, 83, 15)
    stripe = _perfil_curvo("""
        M 26 39 C 43 37 55 24 74 22 L 74 29
        C 57 31 45 44 26 47 Z
    """)
    stripes = _U(stripe, affinity.translate(stripe, yoff=-18), affinity.translate(stripe, yoff=-36))
    cap = _perfil_curvo("""
        M 31 19 C 27 19 25 17 25 14 C 25 10 30 7 36 6
        C 43 4 57 4 64 6 C 70 7 75 10 75 14
        C 75 17 73 19 69 19 Z
    """)
    return _U(body.difference(stripes), cap, affinity.scale(cap, yfact=-1, origin=(50, 50)))


def _libro():
    page = _perfil_curvo("""
        M 10 23 C 23 21 36 24 46 32 L 46 71
        C 35 64 22 60 10 62 C 8 62 6 61 6 59 L 6 27 C 6 25 8 23 10 23 Z
    """)
    cover = _perfil_curvo("""
        M 8 67 C 21 64 37 68 50 76 C 63 68 79 64 92 67
        C 97 68 96 74 92 74 C 76 72 61 76 52 82
        C 51 83 49 83 48 82 C 39 76 24 72 8 74 C 4 74 3 68 8 67 Z
    """)
    return _U(page, affinity.scale(page, xfact=-1, origin=(50, 50)), cover)


def _caballo():
    cuerpo = _perfil_curvo("""
        M 35 41 C 44 32 58 31 70 35 C 82 38 91 36 99 30
        C 94 31 89 31 84 29 C 96 27 103 21 109 16
        C 104 18 101 18 97 18 C 105 13 111 10 118 9
        C 119 6 121 3 125 2 L 125 11 C 129 8 131 7 134 6
        L 132 15 C 138 18 141 24 147 28 C 151 31 154 34 153 38
        C 152 42 148 44 143 42 L 132 37 C 128 37 124 34 122 31
        C 124 41 123 51 119 58 C 122 62 128 65 135 68
        C 142 71 144 74 141 80 L 137 86 C 135 89 129 87 129 84
        L 133 77 C 131 75 127 75 123 74 C 117 73 112 69 110 66
        C 108 72 107 81 106 88 C 106 91 110 93 113 94
        C 116 95 115 99 111 99 L 100 99 C 96 99 95 96 96 92
        L 98 79 C 98 75 97 71 99 67 C 84 75 68 76 55 70
        C 56 76 51 80 52 84 L 59 91 C 62 93 67 93 68 96
        C 69 98 66 99 63 99 L 55 99 C 52 99 50 95 47 91
        L 42 86 C 39 82 41 77 42 74 C 37 78 35 83 35 89
        C 36 92 41 93 42 96 C 43 98 40 99 37 99 L 29 99
        C 25 99 23 96 24 92 L 26 78 C 28 72 32 67 32 62
        C 29 58 28 53 28 49 C 23 52 22 58 21 65
        C 19 77 13 85 4 89 C 8 84 10 79 11 73
        C 6 76 2 76 -1 75 C 6 70 7 63 10 56
        C 15 46 23 40 35 41 Z
    """)
    crin = _perfil_curvo("""
        M 94 30 C 105 28 112 22 122 20 C 125 19 126 23 123 24
        C 113 27 109 34 101 37 C 98 38 95 36 94 30 Z
    """)
    grupa = _perfil_curvo("""
        M 34 54 C 35 46 42 41 50 41 C 53 41 54 44 51 45
        C 44 46 40 50 38 56 C 36 59 31 61 28 60
        L 26 57 C 29 57 32 57 34 54 Z
    """)
    pecho = _perfil_curvo("""
        M 112 45 C 115 43 117 45 117 48 C 116 54 112 59 108 62
        L 111 66 C 112 69 110 71 107 69 C 104 66 103 62 105 59
        C 109 55 111 50 112 45 Z
    """)
    hocico = _S([(142, 63), (138.5, 57.5)], 3.2)
    pasto = _pasto()
    return _U(cuerpo.difference(_U(crin, grupa, pecho, hocico)),
              affinity.translate(affinity.scale(pasto, .52, .75, origin=(0, 0)), -2),
              affinity.translate(affinity.scale(pasto, .7, .65, origin=(0, 0)), 112))


def _panal():
    cells = [_P(_arco_pts(x, y, 16, 30, 330, 5), 3)
             for x, y in ((32, 73), (68, 73), (50, 42))]
    drop = _perfil_curvo("""
        M 50 76 C 52 82 59 87 59 93 C 59 98 55 101 50 101
        C 45 101 41 98 41 93 C 41 87 48 82 50 76 Z
    """)
    return _U(*cells, drop)


GRUPOS = {
    "Baños y accesibilidad": {
        "hombre": ("Hombre", _hombre), "mujer": ("Mujer", _mujer), "bano": ("Baño mixto", _i_hombre_mujer),
        "accesible": ("Accesibilidad", _i_accesible), "cambiador": ("Cambiador de bebé", _i_cambiador),
    },
    "Dirección y seguridad": {
        "salida": ("Salida", _i_salida), "flecha": ("Flecha", _i_flecha), "flecha45": ("Flecha a 45°", _i_flecha_45),
        "flecha_curva": ("Flecha curva", _i_flecha_curva), "extintor": ("Extintor", _i_extintor),
        "auxilios": ("Primeros auxilios", _i_primeros_auxilios), "reunion": ("Punto de reunión", _i_reunion),
        "electrico": ("Riesgo eléctrico", _i_electrico), "atencion": ("Atención", _i_atencion),
        "fuego": ("Fuego", fuego), "camara": ("Cámara", _camara), "frio": ("Frío", _frio),
    },
    "Comercio y servicios": {
        "cafe": ("Café", cafeteria), "restaurante": ("Restaurante", _i_restaurante), "bar": ("Bar", _i_bar),
        "cerveza": ("Cerveza", _i_cerveza), "parrilla": ("Parrilla", _i_parrilla), "wifi": ("WiFi", _i_wifi),
        "tarjeta": ("Tarjeta", _tarjeta), "informacion": ("Información", _informacion),
        "residuos": ("Residuos", _residuos), "regalo": ("Regalo", _regalo),
        "bolsa": ("Bolsa de compras", _bolsa), "etiqueta": ("Etiqueta", _etiqueta),
        "sobre": ("Sobre", _sobre), "poste_barberia": ("Poste de barbería", _poste_barberia),
        "libro": ("Libro abierto", _libro),
    },
    "Transporte y prohibiciones": {
        "estacionamiento": ("Estacionamiento", _i_estacionamiento), "auto": ("Auto", _auto),
        "bicicleta": ("Bicicleta", _bicicleta), "escalera": ("Escalera", _i_escalera),
        "escalera_mecanica": ("Escalera mecánica", _escalera_mecanica),
        "colectivo": ("Colectivo", _colectivo), "combustible": ("Combustible", _combustible),
        "ascensor": ("Ascensor", _i_ascensor), "no_estacionar": ("Prohibido estacionar", _i_estacionar),
        "no_fumar": ("Prohibido fumar", _i_fumar), "no_pasar": ("Prohibido el paso", _i_paso),
        "no_mascotas": ("No mascotas", _i_no_mascotas), "mascotas": ("Mascotas", _pata), "parque": ("Parque", _parque),
    },
    "Decoración": {
        "golfista": ("Golfista", _golfista), "estrella": ("Estrella", _estrella),
        "caballo": ("Caballo", _caballo), "panal": ("Panal", _panal),
    },
}
for _key, _motivo in MOTIVOS.items():
    GRUPOS.setdefault(_motivo["categoria"], {})[_key] = (
        _motivo["nombre"], partial(from_wkt, _motivo["geometria"]),
    )
PICTOGRAMS = {key: value for group in GRUPOS.values() for key, value in group.items()}


@lru_cache(maxsize=None)
def pictogram_shape(key):
    return PICTOGRAMS[key][1]()


def pictogram_placement(layer, width, height):
    shape = pictogram_shape(layer.icon)
    x0, y0, x1, y1 = shape.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    factor = width * layer.width_pct / (100 * (x1 - x0))
    return (affinity.scale(shape, factor, factor, origin=(cx, cy)), (cx, cy),
            (layer.center[0] * width - cx, layer.center[1] * height - cy))
