import abc
import csv
import pathlib
import typing
from collections.abc import Iterable, Sequence

import zipstream
from django.core.exceptions import ImproperlyConfigured
from django.http import StreamingHttpResponse


class CsvWriterEcho:
    def write(self, value: str):
        return value


class DataRowsExporter(abc.ABC):
    http_content_type = None

    def __init__(self, file_suffix=None):
        self._file_suffix = file_suffix

    @abc.abstractmethod
    def __iter__(self):
        pass

    def get_http_content_type(self):
        if not self.http_content_type:
            raise ImproperlyConfigured(
                "%(cls)s is missing the HTTP content type. Define "
                "%(cls)s.http_content_type or override "
                "%(cls)s.get_http_content_type()."
                % {"cls": self.__class__.__name__}
            )
        return self.http_content_type

    @property
    def file_suffix(self):
        return (
            pathlib.Path(self.get_http_content_type()).name
            if not self._file_suffix
            else self._file_suffix
        )

    def to_file(self, file_obj: typing.BinaryIO):
        for row in self:
            file_obj.write(row)

    def to_response(self, filename: str):
        content_type = self.get_http_content_type()
        response = StreamingHttpResponse(self, content_type=content_type)
        if not pathlib.Path(filename).suffix:
            filename = f"{filename}.{self.file_suffix}"
        response["Content-Disposition"] = f"attachment; filename={filename}"
        return response


class CsvDataRowsExporter(DataRowsExporter):
    http_content_type = "text/csv"

    def __init__(
        self,
        data_rows_iter: Iterable[Sequence[str]],
        dialect: typing.Optional[str] = None,
        file_suffix: typing.Optional[str] = None,
        **csv_kwargs,
    ):
        super().__init__(file_suffix=file_suffix)
        self._data_rows_iter = data_rows_iter
        self._data_row_writer = csv.writer(
            CsvWriterEcho(), dialect=dialect, **csv_kwargs
        )

    def __iter__(self):
        data_rows = (
            self._data_row_writer.writerow(row).encode("utf8")
            for row in self._data_rows_iter
        )

        return data_rows


class ZippedDataRowsExporter(DataRowsExporter):
    http_content_type = "application/zip"

    def __init__(self):
        self._zip_stream = zipstream.ZipFile(
            mode="w", compression=zipstream.ZIP_DEFLATED
        )

    def add_data_rows_iter(self, data_rows_iter: typing.Iterable[bytes], filename: str):
        self._zip_stream.write_iter(filename, data_rows_iter)

    def __iter__(self):
        return iter(self._zip_stream)
