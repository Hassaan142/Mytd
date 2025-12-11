import string


def must_be_ascii_uppercase_letter(v):
    if v not in tuple(string.ascii_uppercase):
        raise ValueError('must be ascii uppercase letter')
    return v
