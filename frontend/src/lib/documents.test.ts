import { expect, test, vi } from "vitest";

import { findProblem, uploadDocument } from "@/lib/documents";

test("the file itself is sent, and the browser writes the header of the form", async () => {
  const fetchMock = vi.fn<typeof fetch>(async () => Response.json({}));
  vi.stubGlobal("fetch", fetchMock);
  const file = new File(["Pets are welcome"], "regras.md");

  await uploadDocument("a1", file);

  const [url, init] = fetchMock.mock.calls[0];
  expect(String(url)).toMatch(/\/agents\/a1\/documents$/);
  expect(init?.method).toBe("POST");
  expect(init?.headers).toBeUndefined();
  const sent = (init?.body as FormData).get("file") as File;
  expect([sent.name, sent.size]).toEqual(["regras.md", file.size]);
});

test("photos are accepted, and other images are not", () => {
  const problem = (name: string) => findProblem(new File(["x"], name));

  for (const name of ["a.jpg", "a.JPEG", "a.png", "a.pdf"]) expect(problem(name)).toBeNull();
  for (const name of ["a.heic", "a.gif", "jpg"]) expect(problem(name)).toMatch(/JPG ou PNG/);
});
