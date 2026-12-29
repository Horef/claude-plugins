# make: talk.pdf · make notes: with the speaker's pages · make handout: one page a slide · make sheet: six pages on one, to look at
# make check MINUTES=30: the time for the talk itself · make figures [FIG=name] [PY=python with matplotlib] · make clean
PY ?= python3
TEX = latexmk -lualatex -interaction=nonstopmode -halt-on-error -quiet
SHEET = \documentclass{article}\usepackage[paperwidth=332mm,paperheight=288mm,margin=0mm]{geometry}\usepackage{pdfpages}\begin{document}\includepdf[pages=-,nup=2x3,frame,delta=4 4]{talk.pdf}\end{document}
talk.pdf: talk.tex numbers.tex beamerthemetalk.sty $(wildcard *_numbers.tex figures/*.pdf)
	$(TEX) talk.tex
notes: talk.pdf
	$(TEX) -jobname=talk_notes -usepretex='\def\withnotes{}' talk.tex
handout: talk.pdf
	$(TEX) -jobname=talk_handout -usepretex='\PassOptionsToClass{handout}{beamer}' talk.tex
sheet: talk.pdf
	lualatex -interaction=batchmode -jobname=sheet '$(SHEET)' >/dev/null
# after `make clean` there is no log: then build again
talk.log:
	$(TEX) -g talk.tex
check: talk.pdf talk.log
	$(PY) check_talk.py talk.tex $(if $(MINUTES),--minutes $(MINUTES))
# drawing only on request: file dates of a fresh clone say nothing
figures:
	for f in figures/$(if $(FIG),$(FIG),[!_]*).py; do case $$f in */common.py) ;; *) $(PY) $$f || exit 1;; esac; done
clean:
	rm -f $(foreach e,aux log fls fdb_latexmk nav snm out toc vrb,talk.$(e) talk_notes.$(e) talk_handout.$(e) sheet.$(e)) sheet.pdf
	rm -rf figures/__pycache__
.PHONY: notes handout sheet check figures clean
