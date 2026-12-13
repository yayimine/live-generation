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
