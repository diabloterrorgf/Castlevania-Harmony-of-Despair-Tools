"""How a generator writes an output: into a temporary file that then replaces it. Render the whole text first and pass
it in, so a generator that fails (or is run with a wrong argument) leaves the committed file as it was."""
import os


def write_text(path, text):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf8', newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)
