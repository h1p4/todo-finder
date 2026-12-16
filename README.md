# todo-finder

Herramienta de línea de comandos que encuentra todos los comentarios **TODO, FIXME, HACK, XXX, BUG y NOTE** de un proyecto y los muestra con archivo, línea, autor y texto. Escrita en Python puro (solo librería estándar).

## Características

- Detecta etiquetas dentro de comentarios de casi cualquier lenguaje: `#`, `//`, `/* */`, `--`, `;`, `<!-- -->`, `%` y docstrings.
- Ignora identificadores de código (`todo_list`, `TODO_ITEMS`), así que no da falsos positivos.
- Reconoce el autor con la convención `TODO(nombre): texto`.
- Etiquetas personalizables y búsqueda sin distinguir mayúsculas (`-i`).
- Omite carpetas como `.git`, `node_modules`, `venv`, `__pycache__`, `dist` o `build`, y los archivos binarios.
- Salida en texto, texto agrupado por etiqueta, JSON, CSV o tabla Markdown.
- Opción `--fail-on` para hacer fallar un pipeline de CI si quedan, por ejemplo, `FIXME`.

## Instalación

Requiere Python 3.8 o superior. No tiene dependencias externas.

```bash
git clone https://github.com/h1p4/todo-finder.git
cd todo-finder
python todo_finder.py --help
```

## Uso

```bash
# Escanear el directorio actual
python todo_finder.py

# Escanear una carpeta concreta, agrupando por etiqueta
python todo_finder.py ruta/al/proyecto --group

# Solo FIXME y BUG, sin distinguir mayúsculas
python todo_finder.py -t FIXME,BUG -i

# Solo archivos Python, excluyendo los tests
python todo_finder.py --include "*.py" -e "tests/*"

# Solo los TODO asignados a una persona
python todo_finder.py -a TU_USUARIO

# Generar un informe Markdown
python todo_finder.py -f markdown -o TODOS.md

# En CI: código de salida 1 si queda algún FIXME
python todo_finder.py --fail-on FIXME
```

Ejemplo de salida:

```
app.py:12: TODO: validar la entrada
src/api.js:40: FIXME(ana): manejar el timeout
docs/index.html:7: NOTE: revisar el diseño

Total: 3 (FIXME: 1, NOTE: 1, TODO: 1)
```

### Opciones

| Opción | Descripción |
|---|---|
| `paths` | Archivos o carpetas a escanear (por defecto `.`) |
| `-t, --tags` | Etiquetas separadas por comas (por defecto `TODO,FIXME,HACK,XXX,BUG,NOTE`) |
| `-i, --ignore-case` | No distinguir mayúsculas y minúsculas |
| `-e, --exclude GLOB` | Excluir archivos que coincidan (repetible) |
| `--include GLOB` | Escanear solo los archivos que coincidan (repetible) |
| `--exclude-dir NOMBRE` | Carpeta adicional a ignorar (repetible) |
| `-a, --author` | Filtrar por autor (subcadena, sin distinguir mayúsculas) |
| `-f, --format` | `text`, `json`, `csv` o `markdown` |
| `-g, --group` | Agrupar la salida de texto por etiqueta |
| `-o, --output` | Guardar el informe en un archivo |
| `--fail-on` | Etiquetas que provocan código de salida 1 |

Códigos de salida: `0` correcto, `1` se encontró alguna etiqueta de `--fail-on`, `2` error (ruta inexistente, etc.).

## Tests

```bash
python -m unittest discover -s tests -v
```

Los tests usan directorios temporales y no acceden a la red.

## Licencia

[MIT](LICENSE)
