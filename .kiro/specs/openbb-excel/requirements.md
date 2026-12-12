# Requirements Document

## Project Description (Input)
Financial engineers need the OpenBB Excel add-in backed by the self-hosted API, generated functions and working authentication/Office lifecycle. Transfer unfinished Excel work into this separate delivery after Anthropic acceptance. It does not block prototype deployment.

Maintain the add-in in [norandom/openbb-excel-add-in](https://github.com/norandom/openbb-excel-add-in). Workspace consumes a pinned revision through its `excel-add-in` submodule.

### Select a Workspace instance from Excel

The owner wants to install the add-in once and choose the OpenBB host from its task pane. The manifest identifies where Office loads the add-in. Users can change their Workspace connection independently of that address.

- Before sign-in and from Settings, the user can enter a Workspace origin such as `https://workspace.example.com`, see which host is active, and change it without rebuilding or reinstalling the add-in.
- Remember the selected origin when Excel reopens. Use it for Workspace sign-in under `/api`, built-in data requests under `/data`, and any supported valuation calls under `/modeling/v1`.
- Show the destination before sign-in. On a host change, clear the former session and host-specific widget cache, require sign-in to the new host, and discard late responses from the previous host. If the new host is unreachable or refuses access, identify the host in the error and keep Settings accessible.
- Verify on desktop Excel for Windows and Mac using one manifest and two distinguishable instances. Switch from A to B, reopen Excel and refresh a formula. Verify B supplies the result and receives none of A's credentials. Include a selected instance on a different origin from the hosted add-in to exercise browser cross-origin access.

## Requirements
<!-- Will be generated in /kiro-spec-requirements phase -->


