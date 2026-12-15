WORK ?= ../work
SRC := $(wildcard shared/*.tex shared/*.bib henry/*.tex figures/*.pdf)

all: main_henry.pdf main_shared.pdf
%.pdf: %.tex $(SRC)
	tectonic $<
figures:
	cd scripts && WORK=$(abspath $(WORK)) OUT=$(abspath figures)/ python3 paper_figs.py && WORK=$(abspath $(WORK)) OUT=$(abspath figures)/ python3 paper_schem.py
check:
	python3 -I scripts/check_numbers.py $(WORK)
clean:
	rm -f main_henry.pdf main_shared.pdf
.PHONY: all figures check clean
