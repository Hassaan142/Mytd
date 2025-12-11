from django.views.debug import ExceptionReporter


class ExceptionReporterWithoutTracebackWhenEmailed(ExceptionReporter):
    """Special ExceptionReporter that does not include the traceback frames when being sent because
    it results in message exceeds errors due to the use of django-celery-mail as an email backend and amazon SQS
    as celery broker.
    See also https://github.com/celery/kombu/issues/279"""

    def get_traceback_frames(self):
        if self.is_email:
            return []
        return super().get_traceback_frames()
