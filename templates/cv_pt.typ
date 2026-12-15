// CV compatível com ATS: uma coluna, sem tabelas nem imagens.
#let d = json(bytes(sys.inputs.data))
#let L = ("Resumo", "Experiência", "Formação", "Competências", "Idiomas", "Certificações")

#set document(title: "CV — " + d.nome, author: d.nome)
#set page(paper: "a4", margin: (x: 1.8cm, y: 1.6cm))
#set text(size: 10pt, lang: "pt", hyphenate: false)
#set par(leading: 0.55em)
#let secao(t) = {
  v(0.5em)
  text(size: 11pt, weight: "bold", upper(t))
  v(-0.55em)
  line(length: 100%, stroke: 0.5pt)
}

#text(size: 18pt, weight: "bold", d.nome) \
#d.contato.join(" | ")
#if d.links.len() > 0 [ \ #d.links.join(" | ") ]

#if d.resumo != "" {
  secao(L.at(0))
  d.resumo
}

#if d.experiencias.len() > 0 {
  secao(L.at(1))
  for e in d.experiencias {
    block(below: 0.9em, {
      text(weight: "bold", e.cargo + " — " + e.empresa)
      linebreak()
      (e.periodo, e.local).filter(x => x != "").join(" | ")
      list(..e.bullets.map(b => [#b]))
    })
  }
}

#if d.formacao.len() > 0 {
  secao(L.at(2))
  for f in d.formacao {
    block(below: 0.6em, {
      text(weight: "bold", f.curso)
      " — " + f.instituicao
      if f.periodo != "" { " (" + f.periodo + ")" }
    })
  }
}

#if d.skills.len() > 0 {
  secao(L.at(3))
  d.skills.join(", ")
}

#if d.idiomas.len() > 0 {
  secao(L.at(4))
  d.idiomas.join(", ")
}

#if d.certificacoes.len() > 0 {
  secao(L.at(5))
  list(..d.certificacoes.map(c => [#c]))
}
