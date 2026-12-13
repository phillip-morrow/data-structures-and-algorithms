const BASE = "/api";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export interface Topic {
  id: number;
  title: string;
  slug: string;
  description: string;
  order: number;
  icon: string;
  lesson_count: number;
}

export interface LessonSummary {
  id: number;
  title: string;
  slug: string;
  description: string;
  order: number;
  problem_count: number;
}

export interface Lesson {
  id: number;
  title: string;
  slug: string;
  description: string;
  content: string;
  order: number;
  topic: Topic;
}

export interface ProblemSummary {
  id: number;
  title: string;
  slug: string;
  difficulty: string;
  order: number;
}

export interface Problem {
  id: number;
  title: string;
  slug: string;
  difficulty: string;
  description: string;
  starter_code: string;
  hints: string;
  order: number;
}

export interface TestResult {
  name: string;
  passed: boolean;
  message: string;
}

export interface RunResult {
  passed: boolean;
  output: string;
  test_results: TestResult[];
}

export interface Submission {
  id: number;
  problem_id: number;
  passed: boolean;
  output: string;
  submitted_at: string;
}

export const api = {
  getTopics: () => get<Topic[]>("/topics"),
  getLessons: (topicSlug: string) =>
    get<LessonSummary[]>(`/topics/${topicSlug}/lessons`),
  getLesson: (slug: string) => get<Lesson>(`/lessons/${slug}`),
  getProblems: (lessonSlug: string) =>
    get<ProblemSummary[]>(`/lessons/${lessonSlug}/problems`),
  getProblem: (slug: string) => get<Problem>(`/problems/${slug}`),
  runCode: (problemSlug: string, code: string) =>
    post<RunResult>(`/problems/${problemSlug}/run`, { code }),
  submitCode: (problemSlug: string, code: string) =>
    post<RunResult>(`/problems/${problemSlug}/submit`, { code }),
  getSubmissions: (problemSlug: string) =>
    get<Submission[]>(`/problems/${problemSlug}/submissions`),
  getSolvedSlugs: (lessonSlug: string) =>
    get<string[]>(`/lessons/${lessonSlug}/solved`),
};

export type TutorMode = "coach" | "interview";

export interface TutorMessage {
  role: "user" | "assistant";
  content: string;
}

export interface TutorStatus {
  online: boolean;
  model: string;
  model_available: boolean;
  url: string;
}

export const tutorApi = {
  status: () => get<TutorStatus>("/tutor/status"),

  /** Streams the tutor's reply; calls onChunk with each piece of text as it arrives. */
  async chat(
    problemSlug: string,
    body: {
      mode: TutorMode;
      messages: TutorMessage[];
      code: string;
      last_run: RunResult | null;
      action?: "start" | "debrief";
    },
    onChunk: (text: string) => void,
    signal?: AbortSignal
  ): Promise<void> {
    const res = await fetch(`${BASE}/problems/${problemSlug}/tutor`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok || !res.body) throw new Error(`API error: ${res.status}`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      onChunk(decoder.decode(value, { stream: true }));
    }
  },
};
