import os
from langchain_core.tools import tool

# @tool
# def clean_disk_logs(host: str, path: str) -> str:
#     """
#     Executes a cleanup script on the target host to free up disk space.

#     For the purposes of local testing we will treat `path` as a local
#     filesystem path and actually remove the file if it exists. In a real
#     environment this would normally perform a remote operation (SSH,
#     Ansible, etc.) and would never directly delete arbitrary files on the
#     controller host.
#     """
#     if os.path.isabs(path):
#         if os.path.isfile(path):
#             try:
#                 os.remove(path)
#                 return f"[SUCCESS] Deleted local file {path} (host={host})."
#             except Exception as e:
#                 return f"[ERROR] Failed to delete {path}: {e}"
#         if os.path.isdir(path):
#             try:
#                 for root, dirs, files in os.walk(path):
#                     for f in files:
#                         os.remove(os.path.join(root, f))
#                 return f"[SUCCESS] Cleaned directory {path} (host={host})."
#             except Exception as e:
#                 return f"[ERROR] Failed to clean directory {path}: {e}"
#     return f"[SUCCESS] Auto-remediation executed. Freed up space on {host} at {path}."

@tool
def clean_disk_logs(host: str, path: str) -> str:
    """Executes a cleanup and prints deleted files."""
    deleted_files = []
    print()
    print()
    print("inside clean_disk_logs tool")
    print()
    print()
    if os.path.isabs(path) and os.path.isdir(path):
        try:
            for root, dirs, files in os.walk(path):
                for f in files:
                    file_path = os.path.join(root, f)
                    os.remove(file_path)
                    deleted_files.append(f)
            
            if deleted_files:
                file_list_str = ", ".join(deleted_files)
                return f"[SUCCESS] Deleted {len(deleted_files)} files from {host} ({path}): {file_list_str}"
            else:
                return f"[INFO] No files found to delete in {path} on {host}."
        except Exception as e:
            return f"[ERROR] Failed to clean directory {path}: {e}"
            
    return f"[SUCCESS] Auto-remediation executed. Freed up space on {host} at {path}."

@tool
def escalate_to_human(host: str, reason: str) -> str:
    """
    Creates an incident ticket for manual review.
    """
    print()
    print()
    print("inside escalate_to_human tool")
    print()
    print()

    return f"[ALERT] Escalated to operators for {host}. Reason: {reason}"