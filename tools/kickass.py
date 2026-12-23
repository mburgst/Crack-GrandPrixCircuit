"""KickAssembler helper: assemble one source, return its bytes and its symbols."""
import os
import re
import subprocess
from pathlib import Path

JAR = Path(os.environ.get('KICKASS', r'C:\C64\Tools\Assembler\KickAssembler5\KickAss.jar'))
JAVA = os.environ.get('JAVA', 'java')


def assemble(source, output, libs=(), prg=False, **defines):
    """Assemble source to output (raw, or with load address if prg). libs = import folders."""
    source, output = Path(source).resolve(), Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [JAVA, '-jar', str(JAR), str(source), '-o', str(output),
               '-symbolfile', '-symbolfiledir', str(output.parent)]
    command += [] if prg else ['-binfile']
    for folder in libs:
        command += ['-libdir', str(Path(folder).resolve())]
    command += [f':{k}={v}' for k, v in defines.items()]
    result = subprocess.run(command, cwd=output.parent, capture_output=True, text=True, timeout=120)
    output.with_suffix('.log').write_text(result.stdout+result.stderr)
    if result.returncode or 'Error:' in result.stdout:
        raise SystemExit(result.stdout+result.stderr)
    symbols = (output.parent/(source.stem+'.sym')).read_text()
    return output.read_bytes(), {n: int(v, 16) for n, v in
                                 re.findall(r'\.label\s+(\w+)\s*=\s*\$([0-9a-fA-F]+)', symbols)}
