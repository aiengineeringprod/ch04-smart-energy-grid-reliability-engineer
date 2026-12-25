import { describeError } from '../api';

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="banner banner-error" role="alert" data-testid="error-banner">
      <strong>Request not completed.</strong> {describeError(error)}
    </div>
  );
}
