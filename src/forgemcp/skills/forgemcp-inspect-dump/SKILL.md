---
name: forgemcp-inspect-dump
description: "Inspect an existing C/C++ user-mode crash dump through ForgeMCP LLDB-DAP: threads, stacks, symbols, variables, and available memory. Use for postmortem analysis without launching or resuming the program."
---

# Postmortem dump investigation

Produce a reproducible analysis of an existing dump using the available symbols
and retained memory. Establish which conclusions follow from the dump and which
require live reproduction or an exactly matching build.

## Prepare the inputs

- Discover the current ForgeMCP tools and read their schemas and instructions.
  Use ForgeMCP for supported operations; establish a specific missing capability
  or confirmed malfunction before choosing an alternative.
- Establish the dump path, build provenance, platform, and known symptom.
  When available, use a matching executable, symbols, and corresponding source.
  Do not rebuild the project to obtain a supposedly identical executable for an old dump.
- The dump, optional executable, symbol directories, and source mapping destinations
  must be within `project/...` or `storage/...`.
  Check existence and metadata through Workspace; do not read the entire binary dump
  as UTF-8 or place its contents in the text context.
- Through `debugger_adapters`, choose available `toolset_id` and `adapter` values.
  The initial implementation uses LLDB-DAP. Support for particular dump formats,
  PDB, and DWARF depends on installed LLVM, the target platform, and build files.
- Do not promise support for kernel dumps, remote targets, or a format based on its extension.
  A project build and compilation database are not required to open a dump.

## Open the dump and establish context

1. Call `debugger_open_dump(toolset_id, options=...)`, where
   `options.dump_file` is required and `options.executable` is a known matching binary.
   Add `source_mappings=[{"source": ..., "destination": "project/..."}]`
   and `symbol_directories` only when established as necessary.
2. The result is a `SessionSnapshot`, not an execution receipt. Retain
   `session_id`, `inspection_generation`, `target_state`, and `capabilities`.
   Do not call `debugger_wait` with an invented execution for an existing dump.
3. Expect `mode=dump` and `target_state=dump`; do not require a normal live stop
   notification. Construct
   `stop={"session_id": ..., "generation": inspection_generation}`.
   After an uncertain result, first read the indicated `debugger_get`.
4. With the `modules` capability, request a bounded `debugger_modules` page.
   Treat `symbol_status` as an observation about symbols; an existing source file
   or similar executable name does not confirm that it matches the build.

## Inspect state

1. Obtain `debugger_threads` and use the returned `thread.reference` values.
   If failure information identifies a thread, begin with it; otherwise do not
   label the first listed thread as the crashing one without evidence. Note `truncated`.
2. Call `debugger_stack(session_id, thread, stop, page=...)` for relevant threads.
   Read bounded windows and follow `next_start` only to a sufficient depth.
   Identify the first relevant project frame and its callers.
3. If exception details are available and there is an appropriate stopped context,
   use `debugger_exception_info`. Missing exception information does not prevent
   stack analysis or imply that the captured program did not fail.
4. Through `debugger_scopes(session_id, frame)`, obtain the selected frame's scopes,
   then use `debugger_variables(session_id, reference, page=...)`.
   Use the returned generation-bound handles; do not substitute an address for a handle.
5. With `capabilities.read_memory` and a returned `memory` reference, request
   `debugger_read_memory(session_id, reference, offset, count)` for a small,
   explicit range. Preserve `unreadable_bytes` and missing data as gaps
   in observations, not zeros or evidence of an invalid pointer.
6. With `capabilities.disassemble`, use `debugger_disassemble` with a memory
   reference, offset, and a small explicit count if this helps explain the fault.
   Do not invent register/evaluate/console tools or send raw DAP commands.
7. Read source lines through `workspace_read_file`; inspect symbols through semantic
   tools when an appropriate clangd context is available.
   Locations remain `source_match=unverified` against the loaded image.
   External `root/...` source requires the prescribed Workspace confirmation.

## Boundaries and cleanup

- A dump is a snapshot that may lack some threads, symbols, locals, or memory.
  Do not reconstruct missing data or optimized-out values through guesswork.
- Do not call continue, step, pause, or breakpoint mutations for a dump session.
  It has no live target to resume, and this mode is intended for inspection only.
- On a compatibility error, preserve its type and inspect the relevant inputs
  and symbols. Use `process_get` for a bounded excerpt only if necessary and
  a non-null `adapter_process_id` is available.
  Do not try arbitrary executables or debugger commands without supporting evidence.
- After the investigation, call `debugger_close` for the dump session you created.
  A successful result normally contains `target_outcome=released`; assess
  `adapter_closed` and `error` separately. The dump file must not be deleted.

## Result

Identify the dump and executable/symbols used, the thread and likely failure location,
and the relevant stack and values. Separate confirmed observations, likely causes,
and limitations in dump/symbol/source completeness. Finish with the session state
and the specific additional data needed to check the remaining hypothesis.
