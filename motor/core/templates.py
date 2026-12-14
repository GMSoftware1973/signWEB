"""Plantillas. Las cajas se expresan como fracciones del cartel."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from shapely.geometry.base import BaseGeometry

from core.figuras import (
    amanecer, cafeteria, fuego, herradura, hojas, montanas, panaderia, pinos, taller_mecanico, trigo, uvas,
)
from core.pictograms import pictogram_shape
from core.spec import PictogramSpec, SignSpec, TextLayerSpec

Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class Template:
    name: str
    default: SignSpec
    text_box: Bounds
    ornament_box: Bounds | None = None
    ornament: Callable[[], BaseGeometry] | None = None
    category: str = "General"
    frame: str = "rect"
    subtitle_box: Bounds | None = None
    side_holes: bool = False


TEMPLATES = {
    "rectangular": Template("Rectangular calado", SignSpec(text="TALLER"), (0.09, 0.22, 0.91, 0.76)),
    "cafeteria": Template(
        "Cafetería",
        SignSpec(template="cafeteria", text="CAFÉ", width=300, height=180),
        (0.10, 0.12, 0.90, 0.44),
        (0.27, 0.51, 0.73, 0.88),
        cafeteria,
        "Rubros",
    ),
    "familiar": Template(
        "Familiar con arco",
        SignSpec(template="familiar", text="SERRANO", subtitle="EST. 1998", width=560, height=295,
                 font="Alfa Slab One", border=True, tracking_percent=3),
        (.18, .36, .82, .61), (.31, .65, .69, .88), montanas,
        category="Familia y hogar", frame="family", subtitle_box=(.18, .15, .82, .28), side_holes=True,
    ),
    "numeracion": Template(
        "Numeración de casa",
        SignSpec(template="numeracion", text="137", subtitle="LOS PINOS", width=320, height=145),
        (.19, .36, .81, .86), category="Familia y hogar", frame="round",
        subtitle_box=(.17, .12, .83, .28), side_holes=True,
    ),
    "monograma": Template(
        "Monograma",
        SignSpec(template="monograma", text="MR", width=280, height=185, font="Pacifico",
                 mode="relief", mounting_holes=False),
        (.13, .12, .87, .91), category="Familia y hogar",
    ),
    "jardin": Template(
        "Jardín con estaca",
        SignSpec(template="jardin", text="JARDÍN", width=320, height=310, mounting_holes=False),
        (.10, .50, .90, .74), (.32, .78, .68, .93), hojas, category="Jardín", frame="stake",
    ),
    "taller": Template(
        "Taller mecánico",
        SignSpec(template="taller", text="TALLER", subtitle="MECÁNICA", width=390, height=255),
        (.12, .22, .88, .49), (.28, .54, .72, .88), taller_mecanico,
        category="Rubros", frame="chamfer", subtitle_box=(.18, .08, .82, .18), side_holes=True,
    ),
    "estancia": Template(
        "Estancia entre pinos",
        SignSpec(template="estancia", text="EL REFUGIO", subtitle="ESTANCIA FAMILIAR", width=590, height=270,
                 font="Alfa Slab One", tracking_percent=4),
        (.13, .32, .87, .59), (.30, .63, .70, .84), pinos,
        category="Campo", frame="arc", subtitle_box=(.20, .12, .80, .24), side_holes=True,
    ),
    "rancho": Template(
        "Rancho con herradura",
        SignSpec(template="rancho", text="LA QUERENCIA", subtitle="BUEN CAMINO", width=540, height=255,
                 font="Anton", border=True, tracking_percent=4),
        (.19, .32, .81, .56), (.42, .60, .58, .83), herradura,
        category="Campo", frame="hex", subtitle_box=(.25, .14, .75, .26), side_holes=True,
    ),
    "apellido_oval": Template(
        "Apellido ovalado",
        SignSpec(template="apellido_oval", text="VALVERDE", subtitle="NUESTRA CASA", width=450, height=245,
                 font="Alfa Slab One", tracking_percent=3, border=True),
        (.17, .35, .83, .59), (.36, .64, .64, .83), hojas,
        category="Familia y hogar", frame="oval", subtitle_box=(.24, .19, .76, .28), side_holes=True,
    ),
    "numero_vertical": Template(
        "Número vertical",
        SignSpec(template="numero_vertical", text="208", subtitle="LOS TILOS", width=190, height=290,
                 font="Bebas Neue", tracking_percent=6, bridge_width_mm=4, border=True, mounting_holes=False),
        (.13, .31, .87, .82), category="Familia y hogar", frame="chamfer",
        subtitle_box=(.16, .14, .84, .26),
    ),
    "bienvenida": Template(
        "Bienvenida de entrada",
        SignSpec(template="bienvenida", text="BIENVENIDOS", subtitle="A CASA", width=450, height=220,
                 font="Montserrat ExtraBold", tracking_percent=2.5),
        (.13, .31, .87, .54), (.33, .59, .67, .85), amanecer,
        category="Familia y hogar", frame="ticket", subtitle_box=(.27, .12, .73, .24), side_holes=True,
    ),
    "bodega": Template(
        "Escudo de bodega",
        SignSpec(template="bodega", text="LA CEPA", subtitle="BODEGA", width=390, height=285,
                 font="Alfa Slab One", tracking_percent=4, border=True),
        (.15, .41, .85, .61), (.36, .64, .64, .87), uvas,
        category="Rubros", frame="shield", subtitle_box=(.25, .22, .75, .36), side_holes=True,
    ),
    "panaderia": Template(
        "Panadería artesanal",
        SignSpec(template="panaderia", text="PAN DE CASA", subtitle="MASA MADRE", width=430, height=260,
                 font="Montserrat ExtraBold", tracking_percent=3),
        (.13, .29, .87, .49), (.33, .53, .67, .88), panaderia,
        category="Rubros", frame="round", subtitle_box=(.19, .11, .81, .23), side_holes=True,
    ),
    "parrilla": Template(
        "Parrilla a leña",
        SignSpec(template="parrilla", text="BRASA VIVA", subtitle="PARRILLA", width=410, height=225,
                 font="Anton", tracking_percent=4),
        (.13, .30, .87, .56), (.42, .58, .58, .87), fuego,
        category="Rubros", frame="chamfer", subtitle_box=(.25, .10, .75, .23), side_holes=True,
    ),
    "huerta": Template(
        "Marcador de huerta",
        SignSpec(template="huerta", text="ALBAHACA", width=210, height=280, mounting_holes=False,
                 font="Bebas Neue", tracking_percent=4),
        (.09, .50, .91, .74), (.41, .76, .59, .93), trigo,
        category="Jardín", frame="stake",
    ),
    "nombre": Template(
        "Nombre positivo",
        SignSpec(template="nombre", text="Sofía", width=320, height=145, mounting_holes=False,
                 font="Pacifico", mode="relief", bridge_width_mm=4),
        (.12, .12, .88, .91), category="Familia y hogar",
    ),
    "golf": Template(
        "Medallón de golf",
        SignSpec(template="golf", text="NOMBRE", width=340, height=380, mounting_holes=False,
                 font="Montserrat ExtraBold", border=True, tracking_percent=3,
                 layers=(PictogramSpec("golfista", (.50, .51), 36), *(
                     PictogramSpec("estrella", center, 7)
                     for center in ((.24, .76), (.36, .84), (.50, .87), (.64, .84), (.76, .76))
                 ))),
        (.18, .075, .82, .224), category="Deportes", frame="golf",
    ),
    "placa_conmemorativa": Template(
        "Placa conmemorativa",
        SignSpec(template="placa_conmemorativa", text="ANA BELTRÁN", subtitle="1984 – 2024",
                 width=440, height=208, font="Bree Serif", subtitle_font="Montserrat ExtraBold",
                 border=True, layers=(PictogramSpec("estrella", (.50, .77), 5),)),
        (.15, .39, .85, .63), category="Familia y hogar", frame="double_arc",
        subtitle_box=(.22, .20, .78, .32), side_holes=True,
    ),
    "mascota": Template(
        "Nombre de mascota",
        SignSpec(template="mascota", text="LUNA", subtitle="SU RINCÓN", width=320, height=220,
                 font="Lilita One", subtitle_font="Bree Serif", mounting_holes=False,
                 layers=(PictogramSpec("mascotas", (.50, .72), 18),)),
        (.17, .30, .83, .54), category="Familia y hogar", frame="capsule",
        subtitle_box=(.23, .13, .77, .24),
    ),
    "nombre_barra": Template(
        "Nombre en relieve con barra",
        SignSpec(template="nombre_barra", text="Valentín", width=430, height=135, font="Lobster",
                 mode="relief", mounting_holes=True, bridge_width_mm=4),
        (.12, .12, .88, .91), category="Familia y hogar",
    ),
    "numero_rombo": Template(
        "Numeración en rombo",
        SignSpec(template="numero_rombo", text="82", width=320, height=270, font="Lilita One",
                 border=True, mounting_holes=False),
        (.25, .29, .75, .71), category="Familia y hogar", frame="diamond",
    ),
    "horario_comercial": Template(
        "Horario comercial",
        SignSpec(template="horario_comercial", text="HORARIO", subtitle="LUNES A SÁBADO",
                 width=400, height=255, font="Saira Stencil One", subtitle_font="Montserrat ExtraBold",
                 border=True, layers=(TextLayerSpec("09:00 – 18:00", "Bree Serif", (.50, .24), 48),)),
        (.12, .60, .88, .82), category="Rubros", frame="stepped",
        subtitle_box=(.17, .41, .83, .53), side_holes=True,
    ),
    "abierto": Template(
        "Abierto vintage",
        SignSpec(template="abierto", text="ABIERTO", subtitle="PASÁ A VER", width=355, height=180,
                 font="Lobster", subtitle_font="Bebas Neue", border=True, mounting_holes=False),
        (.14, .38, .86, .75), category="Rubros", frame="vintage", subtitle_box=(.20, .22, .80, .33),
    ),
    "almacen": Template(
        "Almacén de barrio",
        SignSpec(template="almacen", text="EL BARRIO", subtitle="ALMACÉN", width=400, height=305,
                 font="Bree Serif", subtitle_font="Bebas Neue", mounting_holes=False,
                 layers=(PictogramSpec("bolsa", (.50, .71), 17),)),
        (.17, .37, .83, .56), category="Rubros", frame="crest", subtitle_box=(.24, .19, .76, .31),
    ),
    "cerveceria": Template(
        "Cervecería de barril",
        SignSpec(template="cerveceria", text="LA ESPUMA", subtitle="CERVEZA ARTESANAL", width=372,
                 height=360, font="Lilita One", subtitle_font="Bebas Neue", border=True, mounting_holes=False,
                 layers=(PictogramSpec("cerveza", (.50, .70), 24),)),
        (.13, .32, .87, .50), category="Rubros", frame="circle", subtitle_box=(.24, .17, .76, .27),
    ),
    "direccion_derecha": Template(
        "Dirección a la derecha",
        SignSpec(template="direccion_derecha", text="RECEPCIÓN", width=430, height=155,
                 font="Saira Stencil One", mounting_holes=False),
        (.10, .35, .73, .65), category="Señalética", frame="arrow_right",
    ),
    "direccion_izquierda": Template(
        "Dirección a la izquierda",
        SignSpec(template="direccion_izquierda", text="ENTRADA", width=430, height=155,
                 font="Saira Stencil One", mounting_holes=False),
        (.27, .35, .90, .65), category="Señalética", frame="arrow_left",
    ),
    "estacionamiento": Template(
        "Estacionamiento",
        SignSpec(template="estacionamiento", text="ESTACIONAMIENTO", subtitle="VISITAS", width=390,
                 height=275, font="Bebas Neue", subtitle_font="Bree Serif", mounting_holes=False,
                 layers=(PictogramSpec("estacionamiento", (.50, .72), 19),)),
        (.12, .31, .88, .54), category="Señalética", frame="octagon", subtitle_box=(.25, .16, .75, .27),
    ),
    "informacion": Template(
        "Puesto de información",
        SignSpec(template="informacion", text="INFORMACIÓN", subtitle="CONSULTAS", width=375,
                 height=241, font="Lilita One", subtitle_font="Bebas Neue",
                 layers=(PictogramSpec("informacion", (.50, .73), 10),)),
        (.13, .32, .87, .55), category="Señalética", frame="capsule", subtitle_box=(.25, .15, .75, .28),
        side_holes=True,
    ),
    "finca": Template(
        "Escudo de finca",
        SignSpec(template="finca", text="LOS ANDES", subtitle="FINCA FAMILIAR", width=450, height=350,
                 font="Bree Serif", subtitle_font="Montserrat ExtraBold", border=True, mounting_holes=False),
        (.14, .37, .86, .58), (.26, .62, .74, .79), montanas, category="Campo",
        frame="crest", subtitle_box=(.24, .22, .76, .33),
    ),
    "sendero": Template(
        "Banderín de sendero",
        SignSpec(template="sendero", text="EL MIRADOR", subtitle="SENDERO", width=345, height=320,
                 font="Saira Stencil One", subtitle_font="Bebas Neue"),
        (.13, .39, .87, .61), (.25, .66, .75, .87), pinos, category="Campo",
        frame="pennant", subtitle_box=(.22, .23, .78, .34),
    ),
    "plantas_aromaticas": Template(
        "Placa para aromáticas",
        SignSpec(template="plantas_aromaticas", text="ROMERO", width=260, height=250,
                 mounting_holes=False, font="Bree Serif"),
        (.11, .51, .89, .73), (.35, .77, .65, .92), hojas, category="Jardín", frame="stake",
    ),
    "club_ciclismo": Template(
        "Medallón de ciclismo",
        SignSpec(template="club_ciclismo", text="PEDAL SUR", subtitle="CLUB CICLISTA", width=370,
                 height=350, font="Lilita One", subtitle_font="Bebas Neue", border=True, mounting_holes=False,
                 layers=(PictogramSpec("bicicleta", (.50, .70), 32),)),
        (.15, .34, .85, .54), category="Deportes", frame="circle", subtitle_box=(.23, .19, .77, .29),
    ),
    "banderin_deportivo": Template(
        "Banderín de club",
        SignSpec(template="banderin_deportivo", text="CLUB DEL SUR", subtitle="EST. 1992", width=340,
                 height=350, font="Saira Stencil One", subtitle_font="Bebas Neue", border=True,
                 layers=(PictogramSpec("estrella", (.50, .72), 19),)),
        (.12, .40, .88, .55), category="Deportes", frame="pennant", subtitle_box=(.20, .24, .80, .35),
    ),
    "evento_bienvenida": Template(
        "Bienvenida de evento",
        SignSpec(template="evento_bienvenida", text="¡Bienvenidos!", subtitle="ANA Y TOMÁS", width=555,
                 height=265, font="Lobster", subtitle_font="Bree Serif", mounting_holes=False),
        (.12, .38, .88, .73), (.37, .75, .63, .90), hojas, category="Eventos",
        frame="double_arc", subtitle_box=(.25, .19, .75, .32),
    ),
    "mesa_evento": Template(
        "Número de mesa",
        SignSpec(template="mesa_evento", text="08", subtitle="MESA", width=190, height=215,
                 font="Lilita One", subtitle_font="Bree Serif", mounting_holes=False, border=True),
        (.21, .45, .79, .81), category="Eventos", frame="vintage", subtitle_box=(.20, .22, .80, .35),
    ),
    "numero_horizontal": Template(
        "Número horizontal con calle",
        SignSpec(template="numero_horizontal", text="208", subtitle="LOS AROMOS", width=500, height=170,
                 font="Black Ops One", subtitle_font="Sniglet ExtraBold"),
        (.13, .22, .39, .78), category="Familia y hogar", frame="capsule",
        subtitle_box=(.45, .32, .87, .68), side_holes=True,
    ),
    "placa_buzon": Template(
        "Placa para buzón",
        SignSpec(template="placa_buzon", text="FAMILIA LEÓN", subtitle="CORREO", width=350,
                 height=155, font="Sniglet ExtraBold", subtitle_font="Montserrat ExtraBold"),
        (.35, .47, .87, .75), (.14, .22, .31, .78), partial(pictogram_shape, "sobre"),
        category="Familia y hogar", frame="round", subtitle_box=(.35, .26, .87, .41), side_holes=True,
    ),
    "barberia_deco": Template(
        "Barbería art déco",
        SignSpec(template="barberia_deco", text="BARBERÍA", subtitle="EL CLUB", width=635, height=420,
                 font="Limelight", subtitle_font="DM Serif Display", border=True),
        (.16, .35, .84, .61), (.37, .65, .63, .90), partial(pictogram_shape, "poste_barberia"),
        category="Rubros", frame="double_arc", subtitle_box=(.24, .17, .76, .29), side_holes=True,
    ),
    "libreria_colgante": Template(
        "Librería colgante",
        SignSpec(template="libreria_colgante", text="EL RINCÓN", subtitle="LIBRERÍA", width=430,
                 height=285, font="DM Serif Display", subtitle_font="Montserrat ExtraBold",
                 border=True, bridge_width_mm=4, tracking_percent=3),
        (.13, .36, .87, .61), (.39, .66, .61, .88), partial(pictogram_shape, "libro"),
        category="Rubros", frame="round", subtitle_box=(.23, .16, .77, .30),
    ),
    "entrada_estancia": Template(
        "Estancia con caballo",
        SignSpec(template="entrada_estancia", text="LOS POTROS", subtitle="ESTANCIA FAMILIAR", width=640,
                 height=355, font="Rye", subtitle_font="Bree Serif", border=True),
        (.15, .35, .85, .62), (.34, .65, .66, .92), partial(pictogram_shape, "caballo"),
        category="Campo", frame="family", subtitle_box=(.21, .17, .79, .28), side_holes=True,
    ),
    "puesto_miel": Template(
        "Puesto de miel",
        SignSpec(template="puesto_miel", text="MIEL PURA", subtitle="DEL MONTE", width=410, height=265,
                 font="Sniglet ExtraBold", subtitle_font="Oleo Script Bold"),
        (.15, .34, .85, .60), (.34, .65, .66, .89), partial(pictogram_shape, "panal"),
        category="Campo", frame="hex", subtitle_box=(.23, .15, .77, .29), side_holes=True,
    ),
    "garaje_vintage": Template(
        "Garaje vintage",
        SignSpec(template="garaje_vintage", text="GARAJE", subtitle="MOTOR CLÁSICO", width=480,
                 height=285, font="Rye", subtitle_font="DM Serif Display", border=True),
        (.16, .36, .84, .61), (.29, .67, .71, .88), partial(pictogram_shape, "auto"),
        category="Taller y garaje", frame="vintage", subtitle_box=(.21, .18, .79, .30), side_holes=True,
    ),
    "identificacion_deposito": Template(
        "Identificación de depósito",
        SignSpec(template="identificacion_deposito", text="B-07", subtitle="DEPÓSITO", width=400,
                 height=235, font="Black Ops One", subtitle_font="Montserrat ExtraBold",
                 border=True, bridge_width_mm=4, tracking_percent=4),
        (.17, .40, .83, .83), category="Taller y garaje", frame="chamfer",
        subtitle_box=(.22, .17, .78, .32), side_holes=True,
    ),
    "directorio_destinos": Template(
        "Directorio de dos destinos",
        SignSpec(template="directorio_destinos", text="RECEPCIÓN", subtitle="ESTACIONAMIENTO",
                 width=475, height=300, font="Sniglet ExtraBold", subtitle_font="Bebas Neue", border=True,
                 layers=(PictogramSpec("flecha", (.315, .68), 9, rotation=180),
                         PictogramSpec("flecha", (.685, .32), 9))),
        (.37, .57, .88, .79), category="Señalética", frame="stepped",
        subtitle_box=(.13, .22, .63, .42), side_holes=True,
    ),
    "placa_puerta": Template(
        "Placa de puerta numerada",
        SignSpec(template="placa_puerta", text="204", subtitle="SALA ÁLAMO", width=255, height=260,
                 font="Limelight", subtitle_font="DM Serif Display", border=True,
                 bridge_width_mm=4, tracking_percent=4),
        (.16, .40, .84, .80), category="Señalética", frame="arc",
        subtitle_box=(.17, .19, .83, .33), side_holes=True,
    ),
    "nombre_mesa_principal": Template(
        "Mesa principal en relieve",
        SignSpec(template="nombre_mesa_principal", text="Alma y Tomás", width=460, height=155,
                 font="Oleo Script Bold", mode="relief", mounting_holes=False, bridge_width_mm=4),
        (.09, .12, .91, .88), category="Eventos",
    ),
    "placa_aniversario": Template(
        "Placa de aniversario",
        SignSpec(template="placa_aniversario", text="25 AÑOS", subtitle="EVA Y JULIÁN", width=560,
                 height=295, font="DM Serif Display", subtitle_font="Oleo Script Bold", border=True),
        (.14, .34, .86, .64), (.35, .68, .65, .86), hojas, category="Eventos",
        frame="inverted", subtitle_box=(.21, .14, .79, .29), side_holes=True,
    ),
}


def get_template(key: str) -> Template:
    try:
        return TEMPLATES[key]
    except KeyError:
        raise ValueError("La plantilla del proyecto no está disponible.") from None
