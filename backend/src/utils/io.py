import io
import os
import sys
import typing

from django.core.files.utils import FileProxyMixin


def iterable_to_stream(
    iterable, buffer_size=io.DEFAULT_BUFFER_SIZE
) -> io.BufferedReader:
    """
    Credits to https://stackoverflow.com/a/20260030

    Lets you use an iterable (e.g. a generator) that yields byte strings as a read-only
    input stream.

    The stream implements Python 3's newer I/O API (available in Python 2's io module).
    For efficiency, the stream is buffered.
    """

    class IterStream(io.RawIOBase):
        def __init__(self):
            self.leftover = None

        def readable(self):
            return True

        def readinto(self, b):
            try:
                length = len(b)  # We're supposed to return at most this much
                chunk = self.leftover or next(iterable)
                output, self.leftover = chunk[:length], chunk[length:]
                b[: len(output)] = output
                return len(output)
            except StopIteration:
                return 0  # indicate EOF

    return io.BufferedReader(IterStream(), buffer_size=buffer_size)


class NamedFileWrapper(FileProxyMixin):
    close = property(lambda self: self.file.close)

    def __init__(self, file, name):
        self.file = file
        self._name = name

    @property
    def name(self) -> str:
        return self._name


class DevNull(io.BufferedIOBase):
    """Alternative to os.devnull that does not need to be closed"""

    def write(self, b):
        pass


class SuppressOutput:
    def __enter__(self):
        self._devnull = os.open(os.devnull, os.O_RDWR)
        self._original_stdout = sys.stdout
        self._original_stderr = sys.stderr
        sys.stdout = DevNull()
        sys.stderr = DevNull()

    def __exit__(self, exc_type, exc_val, exc_tb):
        sys.stdout = self._original_stdout
        sys.stderr = self._original_stderr


def fp_to_iterable(
    fp: typing.BinaryIO, chunk_size=io.DEFAULT_BUFFER_SIZE
) -> typing.Generator[bytes, None, None]:
    while True:
        chunk = fp.read(chunk_size)
        if not chunk:
            break
        yield chunk
