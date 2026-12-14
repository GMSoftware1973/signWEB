"""Ajuste de arcos de optiMAX, dxf_salida.py (11563fd)."""

import math

import numpy as np


TOL_ARCOS = 0.02
MIN_TRAMOS = 8
R_MAX = 1e5


def _circulo(a, b, c):
    """Centro y radio del círculo que pasa por a, b, c (None si están alineados)."""
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    a2, b2, c2 = a[0] ** 2 + a[1] ** 2, b[0] ** 2 + b[1] ** 2, c[0] ** 2 + c[1] ** 2
    ux = (a2 * (b[1] - c[1]) + b2 * (c[1] - a[1]) + c2 * (a[1] - b[1])) / d
    uy = (a2 * (c[0] - b[0]) + b2 * (a[0] - c[0]) + c2 * (b[0] - a[0])) / d
    return ux, uy, math.hypot(a[0] - ux, a[1] - uy)


def _recta(P, i, j, tol):
    """¿Los vértices i..j están todos a menos de tol del segmento P[i]–P[j]?"""
    if j - i < 2:
        return True
    a, b = P[i], P[j]
    ab = b - a
    L2 = float(ab @ ab)
    Q = P[i + 1:j] - a
    if L2 < 1e-18:
        return bool(np.all(np.hypot(Q[:, 0], Q[:, 1]) <= tol))
    t = np.clip(Q @ ab / L2, 0.0, 1.0)
    D = Q - t[:, None] * ab
    return bool(np.all(np.hypot(D[:, 0], D[:, 1]) <= tol))


def _arco(P, i, j, tol):
    """Ángulo barrido (con signo, + antihorario) del arco que pasa por P[i], P[(i+j)//2] y P[j], si
    los vértices i..j y el punto medio de cada tramo quedan a menos de tol de él y lo recorren en un
    solo sentido; None si no."""
    c = _circulo(P[i], P[(i + j) // 2], P[j])
    if c is None or c[2] > R_MAX:
        return None
    cx, cy, r = c
    V = P[i:j + 1]
    M = (V[:-1] + V[1:]) / 2                       # el tramo se aparta del arco más en su punto medio
    if np.any(np.abs(np.hypot(V[:, 0] - cx, V[:, 1] - cy) - r) > tol) or \
            np.any(np.abs(np.hypot(M[:, 0] - cx, M[:, 1] - cy) - r) > tol):
        return None
    ang = np.unwrap(np.arctan2(V[:, 1] - cy, V[:, 0] - cx))
    d = np.diff(ang)
    if not (np.all(d > 1e-12) or np.all(d < -1e-12)):
        return None
    barrido = float(ang[-1] - ang[0])
    return barrido if abs(barrido) < 2 * math.pi - 1e-6 else None


def _mas_largo(prueba, j0, n):
    """Mayor j en [j0, n) con prueba(j) verdadera, avanzando a saltos que se duplican y afinando por
    bisección (rápido con curvas de cientos de vértices). Solo devuelve j que pasaron la prueba;
    None si ni j0 pasa."""
    if j0 >= n:
        return None, None
    r0 = prueba(j0)
    if r0 is None:
        return None, None
    ok, r_ok, paso = j0, r0, 1
    while True:                                    # galope: ok pasa, ok + paso todavía no se sabe
        j = ok + paso
        if j >= n:
            j = n - 1
            if j == ok:
                return ok, r_ok
        r = prueba(j)
        if r is None:
            mal = j
            break
        ok, r_ok, paso = j, r, paso * 2
        if ok == n - 1:
            return ok, r_ok
    while mal - ok > 1:                            # bisección entre el último que pasó y el que no
        m = (ok + mal) // 2
        r = prueba(m)
        if r is None:
            mal = m
        else:
            ok, r_ok = m, r
    return ok, r_ok


def ajustar_arcos(pts, cerrado, tol=TOL_ARCOS):
    """Puntos (sin arcos) -> [(x, y, bulge)] con rectas y arcos. Conserva el primer punto (el arranque
    que eligió el orden de corte) y los extremos de cada tramo caen sobre vértices originales."""
    P = np.asarray(pts, dtype=float)[:, :2]
    if cerrado and len(P) > 1 and np.hypot(*(P[0] - P[-1])) > 1e-9:
        P = np.vstack([P, P[:1]])
    n = len(P)
    out, i = [], 0
    while i < n - 1:
        jl, _ = _mas_largo(lambda j: True if _recta(P, i, j, tol) else None, i + 1, n)
        ja, barrido = _mas_largo(lambda j: _arco(P, i, j, tol), i + 2, n)
        if ja is not None and ja > jl:
            out.append((float(P[i, 0]), float(P[i, 1]), math.tan(barrido / 4)))
            i = ja
        else:
            out.append((float(P[i, 0]), float(P[i, 1]), 0.0))
            i = jl
    if not cerrado:
        out.append((float(P[-1, 0]), float(P[-1, 1]), 0.0))
    return out
