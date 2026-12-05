import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ThemeProvider } from '../context/ThemeContext';
import {
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusBadge,
  SuccessBanner,
  TooltipHint,
} from '../components/ui/Primitives';
import { LoginPage } from '../pages/LoginPage';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: null,
    isLoading: false,
    login: vi.fn(),
    loginDemo: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

describe('PredictIQ Frontend Components', () => {
  it('renders KPI card with value and delta', () => {
    render(
      <KpiCard
        title="Total Revenue"
        value="$125,000"
        delta="+12.4% MoM"
        deltaPositive={true}
        icon={<span>$</span>}
      />
    );
    expect(screen.getByText('Total Revenue')).toBeInTheDocument();
    expect(screen.getByText('$125,000')).toBeInTheDocument();
    expect(screen.getByText('+12.4% MoM')).toBeInTheDocument();
  });

  it('triggers retry callback on ErrorBanner', () => {
    const onRetry = vi.fn();
    render(<ErrorBanner message="Network timeout" onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Network timeout');
    fireEvent.click(screen.getByRole('button', { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('renders EmptyState and StatusBadge cleanly', () => {
    render(
      <div>
        <StatusBadge label="Champion" variant="success" />
        <EmptyState title="No datasets" description="Upload a CSV file to begin." />
      </div>
    );
    expect(screen.getByText('Champion')).toBeInTheDocument();
    expect(screen.getByText('No datasets')).toBeInTheDocument();
  });

  it('switches between Sign In and Create Account on LoginPage and toggles theme', () => {
    render(
      <ThemeProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getByText('PredictIQ')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Sign In to Workspace/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Explore Demo/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Create Account/i }));
    expect(screen.getByLabelText(/Full Name/i)).toBeInTheDocument();

    const themeBtn = screen.getByRole('button', { name: /Light Mode|Dark Mode/i });
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(false);
  });

  it('renders LoadingState, SuccessBanner, and TooltipHint primitives cleanly', () => {
    render(
      <div>
        <LoadingState label="Training models..." />
        <SuccessBanner message="Model promoted cleanly" />
        <TooltipHint text="Validation-based champion metric" />
      </div>
    );
    expect(screen.getByText('Training models...')).toBeInTheDocument();
    expect(screen.getByText('Model promoted cleanly')).toBeInTheDocument();
    expect(screen.getByRole('tooltip')).toHaveTextContent('Validation-based champion metric');
  });
});
