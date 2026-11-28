using System;
using System.Collections;
using UnityEngine;
using UnityEngine.InputSystem;

namespace CubeCoachGame
{
    public class CubeCoach : MonoBehaviour
    {
        private enum Phase { Playing, Reviewing, Results }

        private ArenaView arena;
        private GameConfig config;
        private string imagePng;
        private bool capturing;
        private string configError;
        private RunSession session;
        private BundledCoach bundledCoach;
        private Review review;
        private Phase phase;
        private int stage = 1;
        private string status;
        private string savedPath;
        private string saveError;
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
            try { config = GameConfig.Load(); }
            catch (Exception exception)
            {
                configError = "Could not load game config: " + exception.Message;
                Debug.LogError(configError);
                return;
            }
            arena = new ArenaView(transform);
            StartLevel(config.Practice());
            if (!BundledCoach.IsInstalled)
                return;

            bundledCoach = new BundledCoach();
            try { bundledCoach.WarmUp(); }
            catch (Exception exception) { Debug.LogWarning(exception.Message); }
        }

        private void StartLevel(Level level)
        {
            session = new RunSession(level, config.playerSpeed);
            imagePng = null;
            arena.ShowLevel(level);
            review = null;
            status = null;
            savedPath = null;
            saveError = null;
            phase = Phase.Playing;
        }

        private void Update()
        {
            if (session == null || phase != Phase.Playing)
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

            session.Step(mask, Time.deltaTime, keyboard?.enterKey.wasPressedThisFrame == true);
            arena.Draw(session);
            if (session.Finished)
                StartCoroutine(FinishRun());
        }

        private void OnApplicationFocus(bool focused)
        {
            if (!focused)
                session?.ReleaseInput();
        }

        private IEnumerator FinishRun()
        {
            try
            {
                savedPath = ReplayStore.Save(session.Replay);
                Debug.Log("Cube Coach replay: " + savedPath);
            }
            catch (Exception exception)
            {
                saveError = "Could not save replay. " + exception.Message;
            }
            phase = Phase.Reviewing;
            capturing = true;
            yield return new WaitForEndOfFrame();
            try
            {
                if (!Application.isBatchMode)
                {
                    var screenshot = ScreenCapture.CaptureScreenshotAsTexture();
                    try
                    {
                        var pixels = ScaleScreenshot(screenshot);
                        imagePng = Convert.ToBase64String(pixels);
                        if (savedPath != null)
                            System.IO.File.WriteAllBytes(System.IO.Path.ChangeExtension(savedPath, ".png"), pixels);
                    }
                    finally { Destroy(screenshot); }
                }
            }
            catch (Exception exception) { Debug.LogWarning("Arena screenshot: " + exception.Message); }
            capturing = false;
            yield return AskCoach();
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

        private IEnumerator AskCoach()
        {
            phase = Phase.Reviewing;
            status = "Local coach is reviewing your run…";
            string json = JsonUtility.ToJson(new ReviewRequest { run = session.Replay, imagePng = imagePng });
            if (bundledCoach != null)
                yield return bundledCoach.Review(json, SetStatus, AcceptReview);
            else
                yield return HttpCoach.Review(json, SetStatus, AcceptReview);
            phase = Phase.Results;
        }

        private void SetStatus(string message) => status = message;

        private void AcceptReview(string json)
        {
            try
            {
                var result = JsonUtility.FromJson<Review>(json);
                if (!ArenaRules.IsValidReview(result))
                {
                    status = "Coach returned an invalid rating or level.";
                    return;
                }
                review = result;
            }
            catch (Exception exception)
            {
                status = "Coach response could not be used. " + exception.Message;
                return;
            }

            if (savedPath == null)
                return;

            try { ReplayStore.SaveReview(savedPath, review); }
            catch (Exception exception) { saveError = "Could not save review. " + exception.Message; }
        }

        private void OnGUI()
        {
            if (configError != null)
                GUI.Box(new Rect(12, 12, Mathf.Max(120, Screen.width - 24), 70), configError);
            if (session == null || capturing)
                return;

            var action = hud.Draw(session, stage, phase == Phase.Reviewing, review, status, saveError);
            switch (action)
            {
                case CoachHud.Action.NextLevel:
                    stage++;
                    if (review.nextLevel.obstacles == null)
                        ArenaRules.PlaceObstacles(review.nextLevel, config.obstacleCount);
                    StartLevel(review.nextLevel);
                    break;
                case CoachHud.Action.Retry:
                    StartCoroutine(AskCoach());
                    break;
                case CoachHud.Action.Practice:
                    stage = 1;
                    StartLevel(config.Practice());
                    break;
            }
        }

        private void OnDestroy()
        {
            bundledCoach?.Dispose();
            arena?.Dispose();
        }
    }
}
