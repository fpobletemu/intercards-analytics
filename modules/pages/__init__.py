"""
pages/__init__.py
=================
Paquete de módulos de página (Page Module Pattern).

Cada módulo expone una función ``render_*(ctx)`` que encapsula
el contenido completo de una pestaña de la aplicación.

Patrón de diseño:
  - **Page Module Pattern**: cada página es un módulo independiente con
    una interfaz ``render(ctx: AppContext) -> None`` consistente.
  - **Facade Pattern**: ``app.py`` actúa como fachada; ensambla el contexto
    compartido (datos, fechas, snapshot) y lo delega a cada página.
  - **AppContext**: dataclass inmutable que circula el estado compartido
    entre la fachada y las páginas, evitando el acoplamiento a
    ``st.session_state`` en la lógica de negocio.
"""
