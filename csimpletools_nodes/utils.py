import os

LOADABLE_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


class ImagePath:
    @classmethod
    def is_image(cls, name):  # noqa: ANN001, ANN202 - pure seam
        """True iff ``name`` has a loadable image extension (case-insensitive)."""
        return name.lower().endswith(LOADABLE_IMAGE_EXTENSIONS)

    @classmethod
    def list_files_flat(cls, directory):  # noqa: ANN001, ANN202 - pure seam
        """Return image paths directly inside ``directory``, alphabetical order."""
        if not directory or not os.path.isdir(directory):
            return []
        names = [e.name for e in os.scandir(directory) if e.is_file() and cls.is_image(e.name)]
        names.sort(key=str.lower)
        return [os.path.join(directory, n) for n in names]

    @classmethod
    def list_files_dfs(cls, directory):  # noqa: ANN001, ANN202 - pure seam
        """Return image paths under ``directory`` in depth-first pre-order.

        Within each directory, files are emitted alphabetically (by name,
        case-insensitive) BEFORE descending into subdirectories — and the
        subdirectories themselves are visited alphabetically. This gives a
        stable, intuitive DFS order.
        """
        if not directory or not os.path.isdir(directory):
            return []
        results = []

        def visit(path):
            entries = list(os.scandir(path))
            files = sorted(
                (e for e in entries if e.is_file() and cls.is_image(e.name)),
                key=lambda e: e.name.lower(),
            )
            subdirs = sorted((e for e in entries if e.is_dir()), key=lambda e: e.name.lower())
            # emit this directory's files first, then recurse into each subdir in order
            for f in files:
                results.append(f.path)
            for d in subdirs:
                visit(d.path)

        visit(directory)
        return results

    @classmethod
    def collect_paths(cls, directory, include_subdirectories):  # noqa: ANN001, ANN202
        if include_subdirectories:
            return cls.list_files_dfs(directory)
        return cls.list_files_flat(directory)
