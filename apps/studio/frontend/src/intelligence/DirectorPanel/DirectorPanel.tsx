import type {
  StoryAnalysis,
} from "../../engine";

import {
  Badge,
  Button,
  Card,
} from "../../components/ui";

import "./DirectorPanel.css";

interface DirectorPanelProps {
  analysis: StoryAnalysis | null;
  loading: boolean;
  error: string;
  onAnalyze: () => void;
}

function severityTone(
  severity: "info" | "warning" | "critical",
): "neutral" | "warning" | "danger" {
  if (severity === "critical") {
    return "danger";
  }

  if (severity === "warning") {
    return "warning";
  }

  return "neutral";
}

export default function DirectorPanel({
  analysis,
  loading,
  error,
  onAnalyze,
}: DirectorPanelProps) {
  return (
    <Card
      title="AI Story Director"
      description="Analyze educational alignment, story structure, and canon completeness."
      action={
        <Button
          onClick={onAnalyze}
          disabled={loading}
        >
          {loading
            ? "Analyzing..."
            : "✨ Analyze Story"}
        </Button>
      }
    >
      <div className="director-panel">
        {error && (
          <div className="director-panel-error">
            {error}
          </div>
        )}

        {!analysis && !error && (
          <div className="director-panel-empty">
            <span>✨</span>

            <strong>
              Your creative director is ready
            </strong>

            <p>
              Analyze this story to receive
              structured recommendations.
            </p>
          </div>
        )}

        {analysis && (
          <>
            {/* v4.35.0 -- findings over scores: the numeric
                "Story Health" ring is gone because the score was a
                simple penalty sum, not a rigorously governed
                formula. The real findings below are the signal. */}
            <section className="director-score">
              <div>
                <Badge
                  tone={
                    analysis.suggestions.length === 0
                      ? "success"
                      : "warning"
                  }
                >
                  {analysis.suggestions.length === 0
                    ? "All clear"
                    : "Review needed"}
                </Badge>

                <h3>
                  {analysis.suggestions.length === 0
                    ? "No structural findings"
                    : `${analysis.suggestions.length} ${
                        analysis.suggestions.length === 1
                          ? "finding"
                          : "findings"
                      }`}
                </h3>

                <p>
                  A structured review of this
                  story's current canon state.
                </p>
              </div>
            </section>

            <section className="director-suggestions">
              <div className="director-section-heading">
                <h3>Recommendations</h3>

                <Badge tone="neutral">
                  {
                    analysis.suggestions
                      .length
                  }
                  {" "}
                  findings
                </Badge>
              </div>

              {analysis.suggestions.length ===
              0 ? (
                <div className="director-success">
                  <span>✓</span>

                  <div>
                    <strong>
                      No issues detected
                    </strong>

                    <p>
                      This story currently passes
                      the foundational Director
                      checks.
                    </p>
                  </div>
                </div>
              ) : (
                analysis.suggestions.map(
                  (suggestion) => (
                    <article
                      key={suggestion.id}
                      className={[
                        "director-suggestion",
                        suggestion.severity,
                      ].join(" ")}
                    >
                      <div className="director-suggestion-heading">
                        <Badge
                          tone={severityTone(
                            suggestion.severity,
                          )}
                        >
                          {suggestion.severity}
                        </Badge>

                        <span>
                          {suggestion.category.replaceAll(
                            "-",
                            " ",
                          )}
                        </span>
                      </div>

                      <strong>
                        {suggestion.title}
                      </strong>

                      <p>
                        {suggestion.message}
                      </p>
                    </article>
                  ),
                )
              )}
            </section>
          </>
        )}
      </div>
    </Card>
  );
}
