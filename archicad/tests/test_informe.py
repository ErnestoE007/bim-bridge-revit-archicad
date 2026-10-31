

def test_cada_omitido_y_error_dice_que_hacer():
    from bimbridge_ac.informe import Informe, PISTA_OMITIDO, PISTA_ERROR
    inf = Informe("x")
    inf.agregar("skipped", "Anotaciones", "Es la etiqueta de una habitación: en Archicad la zona ya muestra su sello.")
    inf.agregar("skipped", "Pisos", "No es planta de edificio en Revit.")
    inf.agregar("skipped", "Otra", "Algo raro.")
    inf.agregar("error", "Muros", "Algo falló.")
    inf.agregar("skipped", "Vistas", "Lo que sea.", hint="La mía.")
    inf.agregar("created", "Muros", "")
    pistas = [it["hint"] for it in inf.items]
    assert "sello" in pistas[0] and "Planta de edificio" in pistas[1]
    assert pistas[2:] == [PISTA_OMITIDO, PISTA_ERROR, "La mía.", None]
