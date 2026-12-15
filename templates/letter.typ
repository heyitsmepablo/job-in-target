// Renderiza o texto produzido por cover_letter.md.j2 (parágrafos separados por linha em branco).
#let d = json(bytes(sys.inputs.data))
#set page(paper: "a4", margin: 2.5cm)
#set text(size: 11pt, hyphenate: false)
#set par(leading: 0.65em, spacing: 1.2em)
#for p in d.texto.split(regex("\n\s*\n")) {
  par(p.trim().split("\n").map(l => [#l]).join(linebreak()))
}
