using System;
using System.Collections;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.InputSystem;

namespace CubeCoachGame
{
    public class CubeCoach : MonoBehaviour
    {
        private ArenaView arena;
        private GameConfig config;
        private bool capturing, forecasting, transitioning;
        private string configError, status, saveError;
        private RunSession session;
        private BundledCoach bundledCoach;
        private Level upcoming;
        private (Run run, Level target, string path)? pendingForecast;
        private Task<Color32[][]> artwork;
        private int visualHistory;
        private int stage = 1;
        private double lastFrameTime;
        private readonly CoachHud hud = new();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Boot()
        {
            if (FindFirstObjectByType<CubeCoach>() == null)
                new GameObject("Cube Coach").AddComponent<CubeCoach>();
        }

        private void Start()
        {
            Application.runInBackground = true;
            Application.targetFrameRate = 60;
            try { config = GameConfig.Load(); }
            catch (Exception exception)
            {
                configError = "Could not load game config: " + exception.Message;
                Debug.LogError(configError);
                return;
            }
            arena = new ArenaView(transform);
            visualHistory = PlayerPrefs.GetInt("visual-history");
            var first = FreshLevel();
            first.visualStyle = Style(visualHistory);
            StartLevel(first, PixelArt.Draw(first.visualSeed, first.visualStyle));
            if (!BundledCoach.IsInstalled)
                return;

            bundledCoach = new BundledCoach();
            try { bundledCoach.WarmUp(); }
            catch (Exception exception) { Debug.LogWarning(exception.Message); }
        }

        private Level FreshLevel()
        {
            var level = config.Practice();
            // A fixed configuration can be played repeatedly without mutating its saved recipe.
            return new Level
            {
                title = level.title, description = level.description, seconds = level.seconds,
                goals = level.goals, obstacles = level.obstacles, playerSpeed = config.playerSpeed,
                mazeSeed = level.mazeSeed,
                visualSeed = UnityEngine.Random.Range(1, int.MaxValue)
            };
        }

        private void StartLevel(Level level, Color32[] pixels)
        {
            session = new RunSession(level, level.playerSpeed);
            arena.ShowLevel(level, pixels);
            transitioning = false;
            upcoming = FreshLevel();
            int seed = upcoming.visualSeed;
            artwork = Task.Run(() => PixelArt.Prepare(seed));
            lastFrameTime = Time.realtimeSinceStartupAsDouble;
        }

        internal static int Style(int history) => (history | history >> 2) & 3;

        private void Update()
        {
            if (session == null || transitioning)
                return;

            var keyboard = Application.isFocused ? Keyboard.current : null;
            int mask = 0;
            if (keyboard != null)
            {
                if (keyboard.wKey.isPressed) mask |= RunSession.Up;
                if (keyboard.aKey.isPressed) mask |= RunSession.Left;
                if (keyboard.sKey.isPressed) mask |= RunSession.Down;
                if (keyboard.dKey.isPressed) mask |= RunSession.Right;
            }

            double now = Time.realtimeSinceStartupAsDouble;
            session.Step(mask, (float)(now - lastFrameTime), keyboard?.enterKey.wasPressedThisFrame == true);
            lastFrameTime = now;
            arena.Draw(session);
            if (session.Finished)
                StartCoroutine(FinishRun());
            else if (!forecasting && pendingForecast is { } queued)
            {
                pendingForecast = null;
                StartCoroutine(Forecast(queued.run, queued.target, queued.path));
            }
        }

        private void OnApplicationFocus(bool focused)
        {
            if (!focused)
                session?.ReleaseInput();
        }

        private IEnumerator FinishRun()
        {
            var run = session.Replay;
            string savedPath = null;
            saveError = null;
            try
            {
                savedPath = ReplayStore.Save(run);
                Debug.Log("Cube Coach replay: " + savedPath);
            }
            catch (Exception exception)
            {
                saveError = "Could not save replay. " + exception.Message;
            }
            transitioning = true;
            capturing = true;
            if (!Application.isBatchMode)
                yield return new WaitForEndOfFrame();
            try
            {
                if (!Application.isBatchMode)
                {
                    var screenshot = ScreenCapture.CaptureScreenshotAsTexture();
                    try
                    {
                        var thumbnailBytes = ScaleScreenshot(screenshot);
                        if (savedPath != null)
                            System.IO.File.WriteAllBytes(System.IO.Path.ChangeExtension(savedPath, ".png"), thumbnailBytes);
                    }
                    finally { Destroy(screenshot); }
                }
            }
            catch (Exception exception) { Debug.LogWarning("Arena screenshot: " + exception.Message); }
            capturing = false;
            int cues = (run.nearMisses > 0 ? PixelArt.GoalCue : 0) |
                (run.blockedSeconds >= 0.6f || run.enemyHits > 0 ? PixelArt.WallCue : 0);
            if (run.endReason != "enter" || run.duration >= 3)
            {
                visualHistory = ((visualHistory << 2) | cues) & 15;
                PlayerPrefs.SetInt("visual-history", visualHistory);
            }

            Level next = upcoming;
            next.visualStyle = Style(visualHistory);
            if (config.layout == "random")
                PaceNext(next, run);
            var pixels = artwork.Status == TaskStatus.RanToCompletion
                ? artwork.Result[next.visualStyle] : PixelArt.Draw(next.visualSeed, next.visualStyle);
            status = run.completed ? $"Cleared in {run.duration:0.0}s" :
                run.endReason == "timeout" ? "Time’s up" : "Run ended";
            stage++;
            StartLevel(next, pixels);
            Debug.Log($"Cube Coach level {stage}: pixel style {next.visualStyle}");
            pendingForecast = (run, next, savedPath);
        }

        private static byte[] ScaleScreenshot(Texture2D source)
        {
            float scale = Mathf.Min(1f, 768f / Mathf.Max(source.width, source.height));
            int width = Mathf.Max(40, Mathf.RoundToInt(source.width * scale));
            int height = Mathf.Max(40, Mathf.RoundToInt(source.height * scale));
            var previous = RenderTexture.active;
            var target = RenderTexture.GetTemporary(width, height, 0);
            var thumbnail = new Texture2D(width, height, TextureFormat.RGB24, false);
            try
            {
                Graphics.Blit(source, target);
                RenderTexture.active = target;
                thumbnail.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                return thumbnail.EncodeToPNG();
            }
            finally
            {
                Destroy(thumbnail);
                RenderTexture.active = previous;
                RenderTexture.ReleaseTemporary(target);
            }
        }

        private static void PaceNext(Level next, Run previous)
        {
            var position = Vector2.zero;
            var remaining = new System.Collections.Generic.List<Point>(next.goals);
            float distance = 0;
            while (remaining.Count > 0)
            {
                int closest = 0;
                float best = float.PositiveInfinity;
                for (int i = 0; i < remaining.Count; i++)
                {
                    float delta = Vector2.Distance(position, new Vector2(remaining[i].x, remaining[i].y));
                    if (delta < best)
                    {
                        best = delta;
                        closest = i;
                    }
                }
                position = new Vector2(remaining[closest].x, remaining[closest].y);
                distance += best;
                remaining.RemoveAt(closest);
            }

            float setup = previous.completed
                ? Mathf.Clamp((previous.duration - previous.distance / previous.playerSpeed) / previous.hits.Count, 0, 2)
                : 0.65f;
            next.playerSpeed = Mathf.Clamp(distance * 1.18f / (20 - next.goals.Length * setup), 1.5f, 8);
        }

        private IEnumerator Forecast(Run run, Level target, string path)
        {
            forecasting = true;
            string json = JsonUtility.ToJson(new ReviewRequest
            {
                run = run,
                targetLayout = new CompactForecast
                {
                    g = Flatten(target.goals), b = Flatten(target.obstacles),
                    p = target.playerSpeed, s = target.seconds, m = target.mazeSeed
                }
            });
            Action<string> progress = message =>
            {
                if (session.Replay.level == target)
                    status = message;
            };
            Action<string> accept = reply =>
            {
                try
                {
                    var result = JsonUtility.FromJson<Review>(reply);
                    if (!ArenaRules.IsValidReview(result))
                        return;
                    result.nextLevel = target;
                    if (session.Replay.level == target)
                        status = $"{result.source} · {result.estimatedSeconds}s forecast";
                    if (path != null)
                        ReplayStore.SaveReview(path, result);
                }
                catch (Exception exception) { Debug.LogWarning(exception.Message); }
            };
            try
            {
                if (bundledCoach != null)
                    yield return bundledCoach.Review(json, progress, accept);
                else
                    yield return HttpCoach.Review(json, progress, accept);
            }
            finally { forecasting = false; }
        }

        private static float[] Flatten(Point[] points)
        {
            var result = new float[(points?.Length ?? 0) * 2];
            for (int i = 0; i < result.Length / 2; i++)
            {
                result[i * 2] = points[i].x;
                result[i * 2 + 1] = points[i].y;
            }
            return result;
        }

        private void OnGUI()
        {
            if (configError != null)
                GUI.Box(new Rect(12, 12, Mathf.Max(120, Screen.width - 24), 70), configError);
            if (session != null && !capturing)
                hud.Draw(session, stage, status, saveError);
        }

        private void OnDestroy()
        {
            bundledCoach?.Dispose();
            arena?.Dispose();
            hud.Dispose();

        }
    }
}
