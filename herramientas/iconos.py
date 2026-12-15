"""Dibuja los íconos de la app instalable (PWA) en web/iconos/.

    python herramientas/iconos.py

Fondo azul de la paleta, «sW» con la Montserrat ExtraBold del motor. El «maskable» deja el dibujo dentro del 80 %
central (Android recorta el ícono en círculo, gota, etc.).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "web" / "iconos"
FUENTE = RAIZ / "motor" / "data" / "fonts" / "Montserrat-ExtraBold.ttf"
AZUL = (31, 95, 174)
BLANCO = (255, 255, 255)
AMBAR = (255, 188, 55)


def icono(lado: int, maskable: bool) -> Image.Image:
    escala = 4  # se dibuja grande y se achica: bordes suaves
    L = lado * escala
    imagen = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(imagen)
    if maskable:
        d.rectangle((0, 0, L, L), fill=AZUL)
        zona = L * .8
    else:
        d.rounded_rectangle((0, 0, L - 1, L - 1), radius=L * .2, fill=AZUL)
        zona = L * .9
    fuente = ImageFont.truetype(str(FUENTE), int(zona * .5))
    partes = [("s", BLANCO), ("W", AMBAR)]
    anchos = [d.textlength(t, font=fuente) for t, _ in partes]
    x = (L - sum(anchos)) / 2
    caja = d.textbbox((0, 0), "sW", font=fuente)
    y = (L - (caja[3] - caja[1])) / 2 - caja[1]
    for (texto, color), ancho in zip(partes, anchos):
        d.text((x, y), texto, font=fuente, fill=color)
        x += ancho
    # Raya de corte (el calado) debajo de las letras
    d.rounded_rectangle((L * .3, y + caja[3] + L * .05, L * .7, y + caja[3] + L * .085), radius=L * .02, fill=BLANCO)
    return imagen.resize((lado, lado), Image.LANCZOS)


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for lado in (192, 512):
        icono(lado, False).save(DESTINO / f"icono-{lado}.png", optimize=True)
        icono(lado, True).save(DESTINO / f"icono-{lado}-maskable.png", optimize=True)
    fondo = Image.new("RGB", (180, 180), AZUL)  # iPhone no usa transparencia
    fondo.paste(icono(180, True), (0, 0))
    fondo.save(DESTINO / "apple-touch-icon.png", optimize=True)
    print("Íconos en", DESTINO)


if __name__ == "__main__":
    main()
