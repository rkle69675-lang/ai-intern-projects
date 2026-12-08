package org.example.store.service;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Distributed lock for one booking slot, backed by Redis {@code SET key value NX EX}. The lock key is one court + one
 * date + one start time, so two requests for the same slot serialize while requests for different slots proceed in
 * parallel. If no Redis connection is available (local dev / unit tests), it falls back to a JVM-local lock with the
 * same tryLock/unlock contract; that fallback is only correct for a single instance.
 */
@Service
public class BookingLockService {
    private static final DefaultRedisScript<Long> UNLOCK_SCRIPT = new DefaultRedisScript<>(
            "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
            Long.class);

    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;
    private final ConcurrentHashMap<String, String> localLocks = new ConcurrentHashMap<>();

    public BookingLockService(ObjectProvider<StringRedisTemplate> redisTemplateProvider) {
        this.redisTemplateProvider = redisTemplateProvider;
    }

    /**
     * Tries to acquire the lock. Returns the ownership token on success, or an empty Optional when another request
     * already holds the lock.
     */
    public Optional<String> tryLock(String key, Duration ttl) {
        String token = UUID.randomUUID().toString();
        StringRedisTemplate redisTemplate = redisTemplateProvider.getIfAvailable();
        if (redisTemplate != null) {
            try {
                Boolean acquired = redisTemplate.opsForValue().setIfAbsent(key, token, ttl);
                if (Boolean.TRUE.equals(acquired)) {
                    return Optional.of(token);
                }
                return Optional.empty();
            } catch (RuntimeException ex) {
                // Redis is down: fall through to the JVM-local lock instead of
                // failing the booking request outright.
            }
        }
        return localLocks.putIfAbsent(key, token) == null ? Optional.of(token) : Optional.empty();
    }

    /** Releases the lock, but only if the given token still owns it. */
    public void unlock(String key, String token) {
        if (key == null || token == null) {
            return;
        }
        StringRedisTemplate redisTemplate = redisTemplateProvider.getIfAvailable();
        if (redisTemplate != null) {
            try {
                redisTemplate.execute(UNLOCK_SCRIPT, List.of(key), token);
                return;
            } catch (RuntimeException ex) {
                // Fall through to the local lock cleanup below.
            }
        }
        localLocks.remove(key, token);
    }
}
