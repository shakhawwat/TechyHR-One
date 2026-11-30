# SupportOps AI Attachment And Human Review Capability Audit

Date: 2026-07-27

## Attachment Storage And Display

Functional upload and download are verified for both customer and staff:

- Upload route: `POST /storage/upload`
- Download route: `GET /storage/download/{storage_key}`
- Customer and staff attachments persisted after backend restart in the recovery baseline.
- Unauthorized cross-customer attachment download returned HTTP 403.

## Current UX Coverage

| Capability | Status | Notes |
| --- | --- | --- |
| Choose image | Complete | File input accepts `image/*`. |
| Preview before send | Complete | Local preview is shown after upload succeeds. |
| Remove before send | Complete | Attachment chip can be removed before submit. |
| Upload failure state | Partial | Generic failure message exists. |
| Upload progress | Missing | Current code shows uploading/disabled state, not progress percentage. |
| Retry | Missing | User must reselect the file. |
| Filename | Partial | Stored and available to attachment renderer. |
| File size | Partial | Stored in payload; not consistently surfaced in UI. |
| Image dimensions | Missing | Not measured in frontend. |
| Thumbnail | Complete | Image attachment renderer displays thumbnails. |
| Open/download | Complete | Authenticated image download works. |
| Reload persistence | Complete | Verified in recovery baseline. |
| Backend restart persistence | Complete | Verified in recovery baseline. |
| Multiple attachments | Partial | Composer state supports multiple sequential attachments; live stress verification pending. |
| Unsupported type | Partial | Frontend accepts images only; backend behavior needs explicit UX test. |
| Oversized file | Partial | Backend enforcement/UX needs live verification. |
| Duplicate selection | Partial | Input reset allows reselection; duplicate UX not explicitly tested. |
| Mobile file selection | Pending | Needs manual device-size verification. |

## Human Review And AI Boundary

Attachments are for human review. AI image understanding is intentionally out of scope for the current product-completion phase.

The current Slice 2 implementation follows this boundary:

- AI suggestions may know that a customer-visible attachment exists.
- AI suggestions may use safe metadata such as attachment count.
- AI suggestions must not claim to inspect, understand, classify, summarize, or describe image contents.
- The workspace tells staff: “Customer attachment available for human review. AI has not inspected its contents.”
- No image bytes, image URLs, or image-content prompts were added to the LLM request path.

## Multimodal AI Conclusion

No implemented path was found that sends uploaded image bytes or image metadata into the AI drafting prompt. Current attachment support is storage/display only. The interface must not imply that AI inspected an image unless a scoped multimodal pipeline is implemented and tested.
