CC ?= cc
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Werror
LIB := build/libmarginmux.so
NATIVE := marginmux/reduce

.PHONY: all test clean
all: $(LIB)

$(LIB): $(NATIVE)/packed.c $(NATIVE)/receipt.h
	mkdir -p build
	$(CC) $(CFLAGS) -fPIC -shared $(NATIVE)/packed.c -o $@

test: all
	python3 -B -m unittest discover -v

clean:
	rm -rf build
