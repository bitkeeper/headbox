# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Writing the files in the state folder: atomically, so a power loss never leaves a half written file """

import os
from os import path

def write_file_atomic(file_name: str, content: str):
    """ write to a temp file and replace the original, so a power loss never leaves a half written file """
    tmp_file_name = file_name + '.tmp'
    with open(tmp_file_name, mode='w', encoding='utf-8') as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_file_name, file_name)
    if os.name == 'posix':
        # make the rename itself persistent
        dir_fd = os.open(path.dirname(path.abspath(file_name)), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
