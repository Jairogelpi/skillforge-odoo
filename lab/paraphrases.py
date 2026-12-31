"""Independent Spanish paraphrases for retrieval evaluation. Synthetic examples only."""
import concurrent.futures
import json
from pathlib import Path
import sys

TASKS = (
    "Actualiza el contacto #{n} ciudad a «Vigo {n}»",
    "Modifica el contacto #{n} correo electrónico a «demo{n}@example.invalid»",
    "Cambia el pedido #{n} referencia a «Cliente {n}»",
    "Establece el producto #{n} precio de venta a {n}",
    "Actualiza el contacto #{n} teléfono a «555{n}»",
)
SYSTEM = ("Reformula la petición con naturalidad, como otra persona en una empresa española. "
          "Conserva el significado exacto, el #identificador, los valores y sus comillas. "
          "No añadas condiciones ni datos. Devuelve solo JSON con la clave text.")
STYLES = ("directo", "coloquial", "formal", "administrativo", "breve", "cortés", "con el objeto al inicio",
          "con un sinónimo del verbo", "en primera persona", "en forma de pregunta")


def generate(call, output, start=501):
    def one(i):
        n = start+i
        original = TASKS[i%5].format(n=n)
        prompt = f"Estilo {STYLES[(i//5)%10]}. Solicitud original: {original}"
        response = call(prompt,SYSTEM)
        content = response["choices"][0]["message"]["content"]
        try:
            text = json.loads(content.strip().removeprefix("```json").removesuffix("```"))["text"]
        except (ValueError,TypeError,KeyError,AttributeError):
            text = None
        return dict(index=i,original=original,text=text,cost=response["usage"]["cost"],model=response["model"])
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        with Path(output).open("w",encoding="utf-8") as f:
            for row in pool.map(one,range(100)):
                print(json.dumps(row,ensure_ascii=False),file=f,flush=True)
