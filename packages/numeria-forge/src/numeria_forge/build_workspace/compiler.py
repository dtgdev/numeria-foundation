from __future__ import annotations

from numeria_forge.compiler import Compiler
from numeria_forge.compiler.context import CompilerContext
from numeria_forge.domain.build_workspaces import BuildWorkspace

from .build_result import BuildWorkspaceResult


class BuildWorkspaceCompiler:
    """Compile every package in a build workspace.

    v0.78.0 -- "Workspace Foundation": renamed from `WorkspaceCompiler`
    (see `domain/build_workspaces/models.py`'s `BuildWorkspace` docstring
    for why).
    """

    def __init__(self, compiler: Compiler):
        self.compiler = compiler

    def compile(self, workspace: BuildWorkspace) -> BuildWorkspaceResult:
        results = []

        for package in workspace.packages:
            package_directory = (
                workspace.root_directory
                / package.path
            )

            context = CompilerContext(
                project_root=package_directory,
                source_directory=package_directory,
            )

            results.append(self.compiler.compile(context))

        return BuildWorkspaceResult(
            package_results=tuple(results)
        )
