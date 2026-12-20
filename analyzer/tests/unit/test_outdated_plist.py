# -------------------------------------------------------------------------
#
#  Part of the CodeChecker project, under the Apache License v2.0 with
#  LLVM Exceptions. See LICENSE for license information.
#  SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#
# -------------------------------------------------------------------------
"""Outdated report files are dropped when the build command changes."""


import os
import shutil
import tempfile
import unittest

from codechecker_analyzer.analysis_manager import remove_outdated_results, \
    worker_result_handler
from codechecker_analyzer.util import analyzer_action_hash


class _Action:
    """Minimal build action for the cleanup helper."""

    def __init__(self, source, directory, command, analyzer_type):
        self.source = source
        self.directory = directory
        self.original_command = command
        self.analyzer_type = analyzer_type


def _plist_name(source, analyzer, digest):
    return os.path.basename(source) + '_' + analyzer + '_' + digest + '.plist'


class RemoveOutdatedPlistTest(unittest.TestCase):
    """A changed compilation action must not leave the old plist behind."""

    def test_changed_command_drops_previous_plist(self):
        """Keep the plist for the current command only."""
        output = tempfile.mkdtemp()
        try:
            source = os.path.join(output, 'main.cpp')
            other = os.path.join(output, 'other.cpp')
            action = _Action(
                source, output, 'g++ -c -O2 ' + source, 'clangsa')
            current = analyzer_action_hash(
                source, output, action.original_command)
            old_plist = os.path.join(
                output, _plist_name(source, 'clangsa', 'a' * 32))
            new_plist = os.path.join(
                output, _plist_name(source, 'clangsa', current))
            tidy_plist = os.path.join(
                output, _plist_name(source, 'clang-tidy', 'b' * 32))
            other_plist = os.path.join(
                output, _plist_name(other, 'clangsa', 'c' * 32))

            os.makedirs(os.path.join(output, 'fixit'))
            old_stem = os.path.splitext(os.path.basename(old_plist))[0]
            old_fixit = os.path.join(output, 'fixit', old_stem + '.yaml')
            for path in (old_plist, new_plist, tidy_plist, other_plist,
                         old_fixit, old_plist + '.err'):
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write('report')

            metadata = {'result_source_files': {
                old_plist: source,
                new_plist: source,
                tidy_plist: source,
                other_plist: other}}

            remove_outdated_results([action], metadata, output)

            self.assertFalse(os.path.exists(old_plist))
            self.assertFalse(os.path.exists(old_fixit))
            self.assertFalse(os.path.exists(old_plist + '.err'))
            self.assertTrue(os.path.exists(new_plist))
            self.assertTrue(os.path.exists(tidy_plist))
            self.assertTrue(os.path.exists(other_plist))
            kept = metadata['result_source_files']
            self.assertNotIn(old_plist, kept)
            self.assertEqual(kept[new_plist], source)
            self.assertEqual(kept[tidy_plist], source)
            self.assertEqual(kept[other_plist], other)
        finally:
            shutil.rmtree(output)

    def test_two_current_commands_keep_both_plists(self):
        """Two live commands for one file are not treated as stale."""
        output = tempfile.mkdtemp()
        try:
            source = os.path.join(output, 'main.cpp')
            first = _Action(
                source, output, 'g++ -c -O0 ' + source, 'clangsa')
            second = _Action(
                source, output, 'g++ -c -O2 ' + source, 'clangsa')
            first_hash = analyzer_action_hash(
                source, output, first.original_command)
            second_hash = analyzer_action_hash(
                source, output, second.original_command)
            stale_hash = 'd' * 32
            paths = {
                'first': os.path.join(
                    output, _plist_name(source, 'clangsa', first_hash)),
                'second': os.path.join(
                    output, _plist_name(source, 'clangsa', second_hash)),
                'stale': os.path.join(
                    output, _plist_name(source, 'clangsa', stale_hash))}
            for path in paths.values():
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write('report')

            metadata = {'result_source_files': {
                path: source for path in paths.values()}}
            remove_outdated_results([first, second], metadata, output)

            self.assertTrue(os.path.exists(paths['first']))
            self.assertTrue(os.path.exists(paths['second']))
            self.assertFalse(os.path.exists(paths['stale']))
            self.assertNotIn(paths['stale'], metadata['result_source_files'])
        finally:
            shutil.rmtree(output)

    def test_summary_handler_drops_outdated_plist(self):
        """The analysis summary step deletes the previous plist."""
        output = tempfile.mkdtemp()
        try:
            source = os.path.join(output, 'main.cpp')
            action = _Action(
                source, output, 'g++ -c -DNEW ' + source, 'clangsa')
            current = analyzer_action_hash(
                source, output, action.original_command)
            old_plist = os.path.join(
                output, _plist_name(source, 'clangsa', 'e' * 32))
            new_plist = os.path.join(
                output, _plist_name(source, 'clangsa', current))
            for path in (old_plist, new_plist):
                with open(path, 'w', encoding='utf-8') as handle:
                    handle.write('report')

            metadata = {
                'analyzers': {},
                'result_source_files': {
                    old_plist: source,
                    new_plist: source}}
            worker_result_handler([], metadata, output, [action])

            self.assertFalse(os.path.exists(old_plist))
            self.assertTrue(os.path.exists(new_plist))
            self.assertNotIn(old_plist, metadata['result_source_files'])
        finally:
            shutil.rmtree(output)
