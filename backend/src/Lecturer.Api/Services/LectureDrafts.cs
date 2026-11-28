namespace Lecturer.Api.Services;

/// Shapes of the built-in demo lectures (slides, quiz, tasks).
public record LectureDraft(string Title, string? Description, string? Subject, string Introduction, string Summary, SlideDraft[] Slides, QuizItem[] Exercises, TaskItem[] Tasks);
public record SlideDraft(string Title, string[] Bullets, string Narration = "", VisualDraft? Visual = null, string? Evidence = null);
public record SlideBatch(SlideDraft[] Slides);
public record VisualDraft(string Kind, string Title, VisualItem[] Items, string? Caption);
public record VisualItem(string Label, string Detail, string? Icon);
public record QuizItem(string Question, string[] Options, int CorrectIndex, string Explanation);
public record TaskItem(string Question, string Answer);

public class ServiceException(int status, string message) : Exception(message) { public int Status { get; } = status; }

public static class TextStats
{
    public static int Words(string text) => System.Text.RegularExpressions.Regex.Matches(text, @"\S+").Count;
}
