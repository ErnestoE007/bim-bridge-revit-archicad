"""Borra lo que dibujó p7_puertas.py: todo muro con x ≥ 99 (y sus puertas, que Archicad borra con el muro)."""
from comun import ejecutar
from p7_puertas import borrar_restos


def principal(c):
    print(f"Borrados {borrar_restos(c, [])} muros de prueba (y sus puertas).")


if __name__ == "__main__":
    raise SystemExit(ejecutar(principal))
