"""When the disk says no.

A disk fills up, a folder may be read but not written to, a network drive
goes away half way through. None of that is a fault in Tally, and an
analysis that could not be kept because of it should say what happened and
what to do, never "something went wrong". This module puts such an answer
from the system into words, for the two places Tally writes to:

  a place the person chose   whole(): a project, a download, a report. The
                             file is written beside its place first and
                             moved there once whole and safely on the disk,
                             so a save that fails leaves the old file as it
                             was
  Tally's own folder         in_the_store(): anything storage.py was asked
                             to keep. app.py answers with it whatever was
                             being done
"""

from __future__ import annotations

import errno
import os
import tempfile
from contextlib import contextmanager

from .datasets import Problem
from .storage import give_mode, settle

FULL = {errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC), errno.EFBIG}
REFUSED = {errno.EACCES, errno.EPERM, errno.EROFS}
FULL_ON_WINDOWS = {39, 112}         # ERROR_HANDLE_DISK_FULL, ERROR_DISK_FULL


def kind(e: OSError) -> str | None:
    """What the system would not do: "full", "refused", or None for anything else."""
    if e.errno in FULL or getattr(e, "winerror", None) in FULL_ON_WINDOWS:
        return "full"
    if e.errno in REFUSED or isinstance(e, PermissionError):
        return "refused"
    return None


def at_a_place(e: OSError) -> Problem:
    """The words for a place the person chose. "elsewhere" tells the page
    that another place would do."""
    what = kind(e)
    if what == "full":
        return Problem("There is no room left on that disk, so nothing was saved there. Free some space, or choose another place.", 507, elsewhere=True)
    if what == "refused":
        return Problem("Tally may not write there. Choose another folder, or close the file in any other program.", 403, elsewhere=True)
    if e.errno == errno.ENAMETOOLONG:
        return Problem("That name is too long. Choose a shorter one.", elsewhere=True)
    if e.errno in (errno.ENOENT, errno.ENOTDIR):
        return Problem("That folder is not there any more. Choose another.", 404, elsewhere=True)
    return Problem("That disk could not be written to, so nothing was saved there. If it is a network or removable drive, check that it is still connected, or choose another place.", 507, elsewhere=True)


def in_the_store(e: OSError) -> Problem | None:
    """The words for Tally's own folder, or None when this is not the disk's doing."""
    what = kind(e)
    if what == "full":
        return Problem("The disk Tally keeps its files on is full, so this could not be done. What you already had is as it was. Free some space and try again.", 507)
    if what == "refused":
        return Problem("Tally may not write in the folder it keeps its own files in, so this could not be done. What you already had is as it was. Check that nothing has made that folder read-only, then try again.", 507)
    if e.errno == errno.EIO:
        return Problem("The disk Tally keeps its files on could not be read or written, so this could not be done. The disk may be failing or no longer connected.", 507)
    return None


@contextmanager
def whole(target: str):
    """An open binary file that becomes target once everything is in it, or
    nothing at all. Raises Problem, in plain words, when the place will not
    have it."""
    folder = os.path.dirname(target)
    if not os.path.isdir(folder):
        raise Problem("That folder is not there. Choose another.", 404, elsewhere=True)
    if os.path.isdir(target):
        raise Problem("That is a folder. Choose a name for the file.", elsewhere=True)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tally-", suffix=".part")
        with os.fdopen(fd, "wb") as f:
            yield f
            settle(f)
        give_mode(tmp, target)
        os.replace(tmp, target)
        tmp = None
    except OSError as e:
        raise at_a_place(e) from e
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:         # the drive has gone, and the piece with it
                pass
