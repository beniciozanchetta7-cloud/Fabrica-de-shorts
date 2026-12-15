# Pedido explícito del usuario: videos sin música

Fecha: 2026-12-13. Palabras textuales del usuario en el chat de la fábrica:

> "no le agregues musica, despues la pongo yo por separado"

Uso: en el informe de completitud de la skill (B1–B9), el componente música va con
`verdict: "user_waived"` y `user_override: {kind: "explicit_user_instruction", instruction: "no le agregues musica, despues la pongo yo por separado", evidence: {file: "docs/evidencia/usuario-sin-musica.md", sha256: <sha256 de este archivo>}}`.
No exime ningún otro componente (subtítulos, efectos, ambiente).
