import typing

from track_counting.component.protobuf import events_pb2

AnalysisEventsType = typing.Union[
    events_pb2.AnalysisDataEvent,
    events_pb2.AnalysisStopEvent,
    events_pb2.AnalysisResumeEvent,
    events_pb2.AnalysisErrorEvent,
    events_pb2.AnalysisStartEvent,
]
