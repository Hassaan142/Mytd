import logging
import subprocess
import sys
import tempfile

from typing.io import IO


logger = logging.getLogger(__name__)


class FunZipException(Exception):

    def __init__(self, return_code, msg):
        self.return_code = return_code
        super(FunZipException, self).__init__(msg)


def funzip(fp: IO, length: int = None, password: str = None):
    # `tempfile.SpooledTemporaryFile` is useless since `subprocess.Popen` will call the `fileno()` method
    # on it which causes the contents to be written to disk anyway thus it would act like a tempfile.TemporaryFile`.
    out = tempfile.TemporaryFile()

    p_open_args = ['funzip']
    if password:
        p_open_args.append(f'-{password}')

    fun_zip_p = subprocess.Popen(
        p_open_args,
        stdin=subprocess.PIPE,
        stdout=out,
        stderr=subprocess.PIPE
    )

    try:
        fun_zip_p.stdin.write(fp.read(length))
    except BrokenPipeError:
        pass
    fun_zip_p.stdin.close()

    err = fun_zip_p.stderr.read()
    err_msg = err.decode(sys.getfilesystemencoding())
    fun_zip_p.stderr.close()

    return_code = fun_zip_p.wait()

    out.seek(0)

    # We also pass the when the error code is 4. This error code is raised in different cases.
    # One case we experienced is that the length validation after decompression seems to fail on big files: see
    # the funzip source here: https://github.com/madler/unzip/blob/master/funzip.c#L538
    # If we ignore the error the file still seems to be fine.
    # Since the error code is raised in different cases we also check the stderr message so we can 100% sure the
    # error is raised during validation after decompression.
    if return_code == 4 and "length error" in err_msg:
        logger.warning("Funzip returned error code 4: %s", err_msg)
        return out

    if return_code != 0:
        raise FunZipException(
            return_code,
            err_msg
        )

    return out
