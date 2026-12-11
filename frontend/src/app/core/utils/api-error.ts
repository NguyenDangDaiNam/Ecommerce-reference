/**
 * Turn an HttpErrorResponse into a message that is safe to show to users.
 * FastAPI returns `detail` as a string for business errors but as an array of
 * `{loc, msg}` objects for validation errors (HTTP 422); concatenating that
 * array into a string used to print "[object Object]".
 */
export function extractErrorMessage(err: any, fallback = 'Đã có lỗi xảy ra. Vui lòng thử lại.'): string {
  const detail = err?.error?.detail ?? err?.error?.message;

  if (typeof detail === 'string' && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item: any) => (typeof item === 'string' ? item : item?.msg))
      .filter((msg: any) => typeof msg === 'string' && msg.trim());
    if (messages.length > 0) {
      return messages.join('; ');
    }
  }
  if (detail && typeof detail === 'object' && typeof detail.message === 'string') {
    return detail.message;
  }
  if (err?.status === 0) {
    return 'Không kết nối được tới máy chủ.';
  }
  return fallback;
}
