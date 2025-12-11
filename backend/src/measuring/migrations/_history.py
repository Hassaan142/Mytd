import measuring.models


def argos_measurement_tracking_results_file_directory_path(instance, filename):
    return measuring.models.measurements_file_directory_path(instance.measurement, filename)


def argos_measurement_counting_results_file_directory_path(instance, filename):
    return measuring.models.measurements_file_directory_path(instance.measurement, filename)


