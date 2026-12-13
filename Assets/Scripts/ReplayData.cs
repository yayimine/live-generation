using System;
using System.Collections.Generic;

namespace CubeCoachGame
{
    [Serializable]
    public class Point
    {
        public float x, y;

        public Point(float x, float y)
        {
            this.x = x;
            this.y = y;
        }
    }

    [Serializable]
    public class Level
    {
        public string title, description;
        public float seconds;
        public float playerSpeed;
        public Point[] goals, obstacles;
        public int visualSeed, visualStyle, mazeSeed;
        public GeneratedArt art;
        public MapDesign design;
    }

    [Serializable]
    public class MapDesign
    {
        public string title, source, recipe;
        public int palette;
        public Point[] goals;
        public MapWall[] walls;
        public PatrolPath[] patrols;
    }

    [Serializable]
    public class MapWall
    {
        public float x, y, w, h;
    }

    [Serializable]
    public class PatrolPath
    {
        public Point a, b;
        public float speed;
    }

    [Serializable]
    public class GeneratedArt
    {
        public int seed;
        public string patrol, moss, patrolPrompt, mossPrompt;
    }

    [Serializable]
    internal sealed class ArtMessage
    {
        public ArtRequest art;
        public MapRequest generateMap;
    }

    [Serializable]
    internal sealed class MapRequest
    {
        public int seed;
    }

    [Serializable]
    internal sealed class MapResult
    {
        public int seed;
        public MapDesign design;
    }

    [Serializable]
    internal sealed class ArtRequest
    {
        public int seed, mazeSeed, style, after;
    }

    [Serializable]
    internal sealed class ArtReply
    {
        public GeneratedArt art;
        public MapResult map;
    }

    [Serializable]
    public class InputEvent
    {
        public float time;
        public int mask;
        public Point position;
    }

    [Serializable]
    public class Hit
    {
        public float time;
        public int goal;
    }

    [Serializable]
    public class Run
    {
        public string id;
        public Level level;
        public List<InputEvent> inputs = new();
        public List<Hit> hits = new();
        public float duration, distance, blockedSeconds;
        public int nearMisses, enemyHits;
        public float playerSpeed;
        public string endReason;
        public bool completed;
        public Point finalPosition;
    }

    [Serializable]
    internal sealed class ReviewRequest
    {
        public Run run;
        public CompactForecast targetLayout;
        public bool timed = true;
    }

    [Serializable]
    internal sealed class CompactForecast
    {
        public int v = 1, m;
        public float[] g, b;
        public float p, s;
    }

    [Serializable]
    public class Review
    {
        public int rating;
        public int estimatedSeconds;
        public string feedback, source, notice;
        public Level nextLevel;
    }
}
