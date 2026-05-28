# ──────────────────────────────────────────────────────────────────────────────
# Makefile – Dangerous Dave SMS port (devkitSMS / SDCC)
# ──────────────────────────────────────────────────────────────────────────────
#
# Prerequisites
# ─────────────
#   • SDCC ≥ 4.x        : http://sdcc.sourceforge.net/
#   • devkitSMS         : https://github.com/sverx/devkitSMS
#     – crt0/crt0_sms.rel
#     – SMSlib/SMSlib.lib (pre-built) or build from src/
#     – ihx2sms tool
#
# Directory layout assumed
# ────────────────────────
#   dave_sms/
#     Makefile                ← this file
#     src/
#       dave.c
#       dave_tiles.h
#       dave_maps.h
#       dave_sfx.h
#     SMSlib/
#       src/SMSlib.h
#       SMSlib.lib
#     crt0_sms.rel
#     ihx2sms
#
# Targets
# ───────
#   make          – build dave.sms
#   make clean    – remove generated files
#   make run      – launch in Meka emulator (if installed)
#
# ──────────────────────────────────────────────────────────────────────────────

CC        := sdcc
IHX2SMS   := ./ihx2sms

SMSLIB_DIR := SMSlib
SMSLIB_INC := $(SMSLIB_DIR)/src
SMSLIB_LIB := $(SMSLIB_DIR)/SMSlib.lib
CRT0       := crt0_sms.rel
PEEP_RULES := $(SMSLIB_DIR)/src/peep-rules.txt

PROGNAME   := dave

SRC_DIR    := src
SRCS       := $(SRC_DIR)/dave.c
OBJS       := $(SRCS:$(SRC_DIR)/%.c=%.rel)

# SDCC flags
#   -mz80              : target Z80
#   --max-allocs-per-node : improves code quality at build-time cost
#   --peep-file        : devkitSMS Z80-specific peephole optimisations
#   -I                 : find SMSlib.h
CFLAGS := -mz80 \
           --max-allocs-per-node 100000 \
           --peep-file $(PEEP_RULES) \
           -I$(SMSLIB_INC) \
           -I$(SRC_DIR)

# Linker flags
#   --no-std-crt0      : use devkitSMS crt0 instead of SDCC default
#   --data-loc 0xC000  : RAM starts at 0xC000 on SMS
LDFLAGS := -mz80 \
            --no-std-crt0 \
            --data-loc 0xC000

# ──────────────────────────────────────────────────────────────────────────────

.PHONY: all clean run

all: $(PROGNAME).sms

# Regenerate tile/map data from assets (run before building)
assets:
	python3 tools/convert_assets.py

# Compile each .c → .rel (object)
%.rel: $(SRC_DIR)/%.c
	$(CC) $(CFLAGS) -c $< -o $@

# Link all .rel → .ihx (Intel HEX)
# NOTE: we force re-link every time to avoid stale .ihx after errors
$(PROGNAME).ihx: $(OBJS)
	$(CC) -o $@ $(LDFLAGS) $(CRT0) $(SMSLIB_LIB) $^

# Convert .ihx → .sms ROM image (padded to 32 KB minimum)
$(PROGNAME).sms: $(PROGNAME).ihx
	$(IHX2SMS) $< $@

.PHONY: $(PROGNAME).ihx   # always re-link (see note above)

clean:
	rm -f dave.rel dave.ihx dave.asm dave.sym dave.lst dave.noi dave.lk dave.map dave.sms

# Optional: launch in Meka emulator
run: $(PROGNAME).sms
	meka $<
