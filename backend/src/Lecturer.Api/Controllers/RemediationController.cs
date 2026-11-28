using System.Text.Json;
using System.Text.RegularExpressions;
using Lecturer.Api.Services;
using Lecturer.Core.Entities;
using Lecturer.Infrastructure;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.EntityFrameworkCore;
namespace Lecturer.Api.Controllers;
[ApiController, Route("api/lectures/{lectureId:guid}/remediation"), Authorize]
public class RemediationController(AppDbContext db) : ControllerBase
{
    private Guid Uid => SessionService.UserId(User);
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private IQueryable<Lecture> Accessible => LectureAccess.Readable(db, Uid, User.IsInRole("Admin"));
    [HttpGet]
    public async Task<IActionResult> List(Guid lectureId, CancellationToken ct)
    {
        if (!await Accessible.AnyAsync(l => l.Id == lectureId, ct)) return NotFound();
        return Ok((await db.Remediations.Where(r => r.UserId == Uid && r.LectureId == lectureId && r.ContentJson != "").OrderBy(r => r.QuestionIndex).ToListAsync(ct)).Select(Public));
    }
    private static object Public(Remediation r)
    {
        var p = JsonSerializer.Deserialize<RemediationDraft>(r.ContentJson, Json)!;
        return new { r.Id, r.QuestionIndex, r.Attempts, r.ResolvedAt, p.Explanation, p.SlideIndex, p.Question, p.Options, p.Generated };
    }
    [HttpPost("{questionIndex:int}")]
    public async Task<IActionResult> Create(Guid lectureId, int questionIndex, CancellationToken ct)
    {
        var l = await Accessible.Include(l => l.Slides.OrderBy(s => s.OrderIndex)).FirstOrDefaultAsync(l => l.Id == lectureId, ct); if (l == null) return NotFound();
        var progress = await db.Progress.FindAsync(new object[]{Uid,lectureId}, ct);
        if (l.Slides.Count == 0) return Conflict();
        using var exercises = JsonDocument.Parse(l.ExercisesJson);
        var questions = exercises.RootElement.GetProperty("quiz");
        var answers = progress?.QuizScore != null ? JsonSerializer.Deserialize<int[]>(progress.AnswersJson) : null;
        if (questionIndex < 0 || questionIndex >= questions.GetArrayLength() || answers == null || questionIndex >= answers.Length) return BadRequest();
        var q = questions[questionIndex];
        if (answers[questionIndex] == q.GetProperty("correctIndex").GetInt32()) return BadRequest(new { message = "Этот ответ уже правильный." });
        var row = await db.Remediations.FirstOrDefaultAsync(r => r.UserId == Uid && r.LectureId == lectureId && r.QuestionIndex == questionIndex, ct);
        if (row != null && row.ContentJson != "") { row.ResolvedAt = null; await db.SaveChangesAsync(ct); return Ok(Public(row)); }
        if (row != null && row.CreatedAt > DateTime.UtcNow.AddMinutes(-5)) return Conflict(new {message="Объяснение уже готовится. Попробуйте позже."});
        if (row == null) {
            row = new Remediation { Id = Guid.NewGuid(), UserId = Uid, LectureId = lectureId, QuestionIndex = questionIndex };
            db.Remediations.Add(row);
            try { await db.SaveChangesAsync(ct); } catch (DbUpdateException) { return Conflict(new {message="Объяснение уже готовится. Обновите страницу."}); }
        } else {
            var acquired = await db.Remediations.Where(r => r.Id == row.Id && r.CreatedAt <= DateTime.UtcNow.AddMinutes(-5)).ExecuteUpdateAsync(s => s.SetProperty(r => r.CreatedAt, DateTime.UtcNow), ct);
            if (acquired == 0) return Conflict();
        }
        try {
            var words = Regex.Matches(q.GetProperty("question").GetString()!.ToLowerInvariant(), @"[\p{L}]{4,}").Select(x => x.Value).Distinct().ToArray();
            var related = l.Slides.OrderByDescending(s => words.Count(w => s.NarrationText.Contains(w, StringComparison.OrdinalIgnoreCase))).First();
            RemediationDraft draft;
                var options = q.GetProperty("options").EnumerateArray().Select(o => o.GetString()!).ToArray();
                draft = new(q.GetProperty("explanation").GetString() ?? "", related.OrderIndex, q.GetProperty("question").GetString()!, options.Reverse().ToArray(), 3-q.GetProperty("correctIndex").GetInt32(), q.GetProperty("explanation").GetString() ?? "", false);
            row.ContentJson = JsonSerializer.Serialize(draft, Json); await db.SaveChangesAsync(ct); return Ok(Public(row));
        } catch {
            await db.Remediations.Where(r => r.Id == row.Id && r.ContentJson == "").ExecuteDeleteAsync(CancellationToken.None); throw;
        }
    }
    [HttpPost("{id:guid}/answer")]
    public async Task<IActionResult> Answer(Guid lectureId, Guid id, RemediationAnswer dto, CancellationToken ct)
    {
        if (!await Accessible.AnyAsync(l => l.Id == lectureId, ct)) return NotFound();
        var r = await db.Remediations.FirstOrDefaultAsync(r => r.Id == id && r.UserId == Uid && r.LectureId == lectureId && r.ContentJson != "", ct); if (r == null) return NotFound();
        if (dto.Answer is < 0 or > 3) return BadRequest();
        var d = JsonSerializer.Deserialize<RemediationDraft>(r.ContentJson, Json)!; var correct = dto.Answer == d.CorrectIndex;
        r.Attempts++; if (correct) r.ResolvedAt = DateTime.UtcNow;
        await db.SaveChangesAsync(ct); return Ok(new { correct, explanation = d.AnswerExplanation, r.ResolvedAt });
    }
}
public record RemediationDraft(string Explanation, int SlideIndex, string Question, string[] Options, int CorrectIndex, string AnswerExplanation, bool Generated = false);
public record RemediationAnswer(int Answer);
