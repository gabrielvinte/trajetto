import type { AnalysisFormData, StudentRecord } from "../types/trajetto";

export const cx = (...classes: Array<string | false | null | undefined>) =>
  classes.filter(Boolean).join(" ");

export function normalize(value: unknown) {
  return String(value ?? "")
    .toLocaleLowerCase("pt-BR")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

export function formatDate(value?: string) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("pt-BR");
}

export function sanitizeFilename(value: unknown) {
  return (
    String(value || "egresso")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-zA-Z0-9_-]+/g, "_")
      .replace(/^_+|_+$/g, "") || "egresso"
  );
}

export function validateAnalysisForm(form: AnalysisFormData) {
  const errors: string[] = [];
  if (!form.student_name.trim()) errors.push("Informe o nome do egresso.");
  if (!form.course.trim()) errors.push("Informe o curso.");
  const year = form.graduation_year.trim();
  if (!year) errors.push("Informe o ano de formação.");
  else if (!/^(19|20)\d{2}$/.test(year))
    errors.push("Informe um ano de formação válido.");
  if (!form.linkedin_url.trim() && !form.lattes_url.trim()) {
    errors.push(
      "Informe pelo menos o link do LinkedIn ou do Currículo Lattes.",
    );
  }
  form.additional_networks.forEach((item, index) => {
    if (Boolean(item.name.trim()) !== Boolean(item.url.trim())) {
      errors.push(
        `Complete o nome e o link da fonte complementar ${index + 1}.`,
      );
    }
  });
  return [...new Set(errors)];
}

export function formFromStudent(
  student?: StudentRecord | null,
): AnalysisFormData {
  const urls = student?.network_urls || {};
  return {
    student_name: student?.student_name || "",
    student_email: student?.student_email || "",
    course: student?.course || "",
    graduation_year: String(student?.graduation_year || ""),
    linkedin_url: urls.LinkedIn || "",
    lattes_url: urls.Lattes || "",
    additional_networks: Object.entries(urls)
      .filter(([name]) => !["LinkedIn", "Lattes"].includes(name))
      .map(([name, url]) => ({ name, url })),
  };
}

export function firstValue(value: unknown) {
  if (!value) return "";
  let text = String(value).trim();
  const separators = [/\s*;\s*/i, /\s*\|\s*/i, /\s*,?\s*também\s+/i];
  for (const separator of separators) text = text.split(separator)[0].trim();
  return text;
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
