import { useEffect, useState } from "react";

import { getLesson, listLessons } from "../../../api/build";
import type {
  BuildLessonDetail,
  BuildLessonSummary,
} from "../../../api/build";

import { Badge, Card, StatusMessage } from "../../../components/ui";

/** "Preview lessons" (v0.32.0 -- "Visual Build Explorer"). Reads
 * lesson.md/teacher-guide.md/metadata.yaml, plus worksheet.md/
 * practice-questions.md/challenge-problems.md/discussion-prompts.md
 * (v0.43.0 -- "Lesson Content Generation") from build/lessons/lesson/
 * -- CompileLessonsStage's own output -- whenever a real compile has
 * produced them. */
export default function LessonsTab() {
  const [lessons, setLessons] = useState<BuildLessonSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<BuildLessonDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<
    | "lesson"
    | "teacher-guide"
    | "metadata"
    | "worksheet"
    | "practice-questions"
    | "challenge-problems"
    | "discussion-prompts"
  >("lesson");

  useEffect(() => {
    setLoading(true);

    listLessons()
      .then((result) => {
        setLessons(result);

        if (result.length > 0) {
          setSelectedId(result[0].id);
        }
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load lessons.",
        ),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }

    setDetailLoading(true);

    getLesson(selectedId)
      .then(setDetail)
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Failed to load the lesson.",
        ),
      )
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  if (loading) {
    return <div className="build-studio-loading">Loading lessons…</div>;
  }

  if (error) {
    return <StatusMessage tone="danger">{error}</StatusMessage>;
  }

  if (!lessons || lessons.length === 0) {
    return (
      <StatusMessage tone="info">
        No Lesson entities found in the Canon.
      </StatusMessage>
    );
  }

  const activeAsset = detail
    ? {
        lesson: detail.lesson,
        "teacher-guide": detail.teacher_guide,
        metadata: detail.metadata,
        worksheet: detail.worksheet,
        "practice-questions": detail.practice_questions,
        "challenge-problems": detail.challenge_problems,
        "discussion-prompts": detail.discussion_prompts,
      }[view]
    : null;

  return (
    <div className="build-explorer-split">
      <Card title="Lessons" padding="small" className="build-explorer-list">
        <ul className="build-explorer-picker-list">
          {lessons.map((lesson) => (
            <li key={lesson.id}>
              <button
                type="button"
                className={lesson.id === selectedId ? "active" : ""}
                onClick={() => setSelectedId(lesson.id)}
              >
                <strong>{lesson.name}</strong>
                {lesson.grade_band && <small>{lesson.grade_band}</small>}
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title={detail?.name ?? "Select a lesson"}
        description={
          detail?.grade_band ? `Grade band: ${detail.grade_band}` : undefined
        }
        padding="small"
        className="build-explorer-detail"
      >
        {detailLoading ? (
          <div className="build-studio-loading">Loading…</div>
        ) : detail ? (
          <>
            <div className="build-explorer-view-toggle">
              {(
                [
                  ["lesson", "Lesson"],
                  ["teacher-guide", "Teacher Guide"],
                  ["metadata", "Metadata"],
                  ["worksheet", "Worksheet"],
                  ["practice-questions", "Practice Questions"],
                  ["challenge-problems", "Challenge Problems"],
                  ["discussion-prompts", "Discussion Prompts"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={view === key ? "active" : ""}
                  onClick={() => setView(key)}
                >
                  {label}
                </button>
              ))}
            </div>

            {detail.concept_id && (
              <p>
                <Badge tone="brand">Concept</Badge> {detail.concept_id}
              </p>
            )}

            {activeAsset?.content ? (
              <pre className="build-explorer-asset">
                {activeAsset.content}
              </pre>
            ) : (
              <StatusMessage tone="info">
                Not generated yet -- run a compile to produce{" "}
                <code>{activeAsset?.path}</code>.
              </StatusMessage>
            )}
          </>
        ) : (
          <p>Select a lesson from the list.</p>
        )}
      </Card>
    </div>
  );
}
