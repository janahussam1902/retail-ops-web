import { Component, type ReactNode } from "react";

/** Keeps one broken screen from blanking the whole window. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey: string; message: string; retry: string }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate(previous: { resetKey: string }) {
    if (previous.resetKey !== this.props.resetKey && this.state.failed) this.setState({ failed: false });
  }

  componentDidCatch(error: unknown) {
    console.error(error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="empty">
        <p>{this.props.message}</p>
        <button className="btn" onClick={() => this.setState({ failed: false })}>
          {this.props.retry}
        </button>
      </div>
    );
  }
}
