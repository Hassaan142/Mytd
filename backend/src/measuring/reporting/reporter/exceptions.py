class ReportException(Exception):
    """Base exception for reporting errors"""


class PdrReportException(ReportException):
    """Base report exception for PDF report errors"""


class XlsReportException(ReportException):
    """Base report exception for XLS report errors"""


class EmptyPdfReportException(PdrReportException):
    """Raised when PDF report does not contain any pages"""
