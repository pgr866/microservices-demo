# Lo que puede decir un formulario

*[English](README.md)*

Comprueba lo que manda el usuario antes de llamar a ningún servicio. Lo que no es válido recibe un 422.

| Archivo | Qué es |
|---|---|
| [`validator.go`](validator.go) | Las reglas de los tres formularios: añadir al carrito, comprar y cambiar la moneda |
| [`validator_test.go`](validator_test.go) | Sus tests |
