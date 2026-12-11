#!/usr/bin/env python3
"""Assemble the CPU8 byte instruction set; no third-party dependencies."""
import argparse
from pathlib import Path

OPS = dict(NOP=0, LIT=1, ADDI=2, SUBI=3, ANDI=4, XORI=5, MOVB=6,
           ADDB=7, JMP=8, JZ=9, IN=10, OUT=11, WAIT=14, HALT=15)
OPERAND_OPS = {"LIT", "ADDI", "SUBI", "ANDI", "XORI", "JMP", "JZ", "WAIT"}
# Software-only font: these constants never become a hardware lookup table.
GLYPHS = dict(zip("0123456789ABCDEF", [
    0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07,
    0x7F, 0x6F, 0x77, 0x7C, 0x39, 0x5E, 0x79, 0x71]))
GLYPHS.update(H=0x76, L=0x38, P=0x73, U=0x3E, O=0x5C, R=0x50, T=0x78, N=0x54,
              BLANK=0)
GLYPHS.update({"-": 0x40, "_": 0x08, ".": 0x80})


def assemble(source, words=32):
    if not isinstance(words, int) or not 8 <= words <= 128:
        raise ValueError("program capacity must be 8..128 bytes")
    label_indices, statements = {}, []
    for line_number, line in enumerate(source.splitlines(), 1):
        line = line.split(";", 1)[0].split("#", 1)[0].strip()
        if not line:
            continue
        if ":" in line:
            label, line = line.split(":", 1)
            label = label.strip().upper()
            if not label.isidentifier() or label in label_indices:
                raise ValueError(f"line {line_number}: invalid or duplicate label")
            label_indices[label] = len(statements)
        parts = line.strip().split()
        if not parts:
            continue
        op = parts[0].upper()
        if op not in OPS and op not in ("LDI", "SHOW"):
            raise ValueError(f"line {line_number}: unknown instruction {op}")
        wants_operand = op in OPERAND_OPS or op in ("LDI", "SHOW")
        if len(parts) != (2 if wants_operand else 1):
            raise ValueError(f"line {line_number}: wrong number of operands for {op}")
        statements.append((line_number, op, parts[1] if wants_operand else None))

    def resolve(arg, labels, line_number):
        try:
            return labels[arg.upper()] if arg.upper() in labels else int(arg, 0)
        except ValueError:
            raise ValueError(f"line {line_number}: unknown label or integer {arg}") from None

    # Branch relaxation: expanding one forward jump can move another target
    # past address 15. Only grow encodings; stop when every target is stable.
    sizes = [{"LDI": 2, "SHOW": 3}.get(op, 1) for _, op, _ in statements]
    while True:
        positions = [0]
        for size in sizes:
            positions.append(positions[-1] + size)
        labels = {name: positions[index] for name, index in label_indices.items()}
        changed = False
        for index, (line_number, op, arg) in enumerate(statements):
            if op in ("JMP", "JZ") and resolve(arg, labels, line_number) >= 16 and sizes[index] == 1:
                sizes[index] = 2
                changed = True
        if not changed:
            break
    pc = positions[-1]
    if pc == 0 or pc > words:
        raise ValueError(f"program uses {pc} bytes; capacity is {words} (LDI uses two, SHOW three)")
    result = bytearray()
    for index, (line_number, op, arg) in enumerate(statements):
        value = 0
        if op == "SHOW":
            name = arg.upper()
            dot = name.endswith(".") and len(name) > 1
            if dot:
                name = name[:-1]
            if name not in GLYPHS:
                raise ValueError(f"line {line_number}: unsupported character {arg}")
            value = GLYPHS[name] | (0x80 if dot else 0)
        elif arg is not None:
            value = resolve(arg, labels, line_number)
            limit = 255 if op == "LDI" else words - 1 if op in ("JMP", "JZ") else 15
            if not 0 <= value <= limit:
                raise ValueError(f"line {line_number}: operand must be between 0 and {limit}")
        if op in ("LDI", "SHOW"):
            result.extend((0x10 | value >> 4, 0x10 | value & 15))
            if op == "SHOW":
                result.append(0xB0)
        elif op in ("JMP", "JZ") and sizes[index] == 2:
            result.extend((0xC0 if op == "JMP" else 0xD0, value))
        else:
            result.append(OPS[op] << 4 | value)
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="write raw instruction bytes")
    parser.add_argument("--words", type=int, choices=range(8,129), default=32)
    args = parser.parse_args()
    try:
        program = assemble(args.source.read_text(), args.words)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.output:
        args.output.write_bytes(program)
    else:
        print(program.hex(" "))


if __name__ == "__main__":
    main()
