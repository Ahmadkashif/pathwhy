# Spec

**User:** someone whose JSONPath address returns an empty list, in a test, a script or an automation tool.

## Acceptance criteria

1. Gets every case of the official JSONPath compliance test suite right, both valid and refused.
2. Shows how many values are left after each step, and names the first step that finds nothing.
3. Offers up to three changes. Each is a valid address that does find something. If there is none, it says so.
4. Finds a mistake that sits earlier than the step where the address fails.
5. For a test that nothing passes, shows how many items pass each part.
6. For an address outside the standard, says where, why and, when clear, what to write instead.
7. Is scored on planted mistakes in unused public documents against a simple closest-name method.

## Out of scope

Additions of single libraries, two mistakes at once, changing documents, and very large files.
