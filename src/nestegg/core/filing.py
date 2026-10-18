from enum import Enum


class FilingStatus(str, Enum):
    SINGLE = "single"
    MFJ = "mfj"  # married filing jointly (also use for qualifying surviving spouse)
    MFS = "mfs"  # married filing separately
    HOH = "hoh"  # head of household
