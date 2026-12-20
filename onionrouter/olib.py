import os
import re


def cross_input(text):
    return input(text)


def get_full_path_files_for_dir(directory_path):
    """
    List all filepaths in a dir recursively
    """
    return {os.path.join(dirpath, fname) for dirpath, dirnames, filenames
                in tuple(os.walk(directory_path))
                for fname in filenames}


def find_file(directory_path, filename):
    """
    Find filename in a dir recursively
    """
    return next((x for x in get_full_path_files_for_dir(directory_path)
                 if filename == os.path.split(x)[-1]), None)


def find_files_with_suffix(directory_path, suffix):
    all_files = get_full_path_files_for_dir(directory_path)
    matcher = re.compile(rf".*\.{suffix}$", re.IGNORECASE)
    return (a_file for a_file in all_files if re.match(matcher, a_file))
