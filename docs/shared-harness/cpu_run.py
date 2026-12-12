"""Status: COMPLETE
Purpose: Run one command and write the CPU seconds of it and of every process it starts (the whole process tree) to a report file.
Used by `run-tests.js --cpu` (work order 78), which wants the CPU cost of each test file, not only its wall time.
Usage: python cpu_run.py REPORT.json -- COMMAND [ARGS...]
The exit code is the exit code of COMMAND; its output goes to the same stdout and stderr. The report is {"cpu": seconds, "user": s, "kernel": s}.
Windows: this process joins a job object, every child joins it too, and the job accounting gives the sum (children that already ended count).
Other systems: resource.getrusage(RUSAGE_CHILDREN) after the wait (children that were waited for).
The start-up of this wrapper itself (about 0.05 s) is inside the number.
"""
import json
import subprocess
import sys


def windows_job():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    job = k32.CreateJobObjectW(None, None)
    if not job or not k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
        return None

    class Basic(ctypes.Structure):
        _fields_ = [('TotalUserTime', ctypes.c_int64), ('TotalKernelTime', ctypes.c_int64),
                    ('ThisPeriodTotalUserTime', ctypes.c_int64), ('ThisPeriodTotalKernelTime', ctypes.c_int64),
                    ('TotalPageFaultCount', wintypes.DWORD), ('TotalProcesses', wintypes.DWORD),
                    ('ActiveProcesses', wintypes.DWORD), ('TotalTerminatedProcesses', wintypes.DWORD)]

    def read():
        info = Basic()
        ok = k32.QueryInformationJobObject(job, 1, ctypes.byref(info), ctypes.sizeof(info), None)   # 1 = JobObjectBasicAccountingInformation
        return (info.TotalUserTime / 1e7, info.TotalKernelTime / 1e7) if ok else None
    return read


def main():
    if len(sys.argv) < 4 or sys.argv[2] != '--':
        print(__doc__)
        return 2
    report, command = sys.argv[1], sys.argv[3:]
    read = windows_job() if sys.platform == 'win32' else None
    code = subprocess.call(command)
    if read:
        usage = read()
    else:
        import resource
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        usage = (r.ru_utime, r.ru_stime)
    if usage:
        with open(report, 'w') as handle:
            json.dump({'cpu': round(usage[0] + usage[1], 3), 'user': round(usage[0], 3), 'kernel': round(usage[1], 3)}, handle)
    return code


if __name__ == '__main__':
    sys.exit(main())
