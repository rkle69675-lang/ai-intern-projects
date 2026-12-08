package org.example.store.service;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.time.Duration;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class BookingLockServiceTest {
    @Mock
    private ObjectProvider<StringRedisTemplate> redisTemplateProvider;

    @Test
    void tryLock_withoutRedis_localFallbackGrantsOnceThenDeniesUntilUnlock() {
        when(redisTemplateProvider.getIfAvailable()).thenReturn(null);
        BookingLockService lockService = new BookingLockService(redisTemplateProvider);
        String key = "booking:lock:court:1:2026-12-10:09:00";

        Optional<String> first = lockService.tryLock(key, Duration.ofSeconds(10));
        assertTrue(first.isPresent());
        assertTrue(lockService.tryLock(key, Duration.ofSeconds(10)).isEmpty());

        lockService.unlock(key, first.get());

        assertTrue(lockService.tryLock(key, Duration.ofSeconds(10)).isPresent());
    }

    @Test
    void unlock_withWrongToken_keepsLockHeld() {
        when(redisTemplateProvider.getIfAvailable()).thenReturn(null);
        BookingLockService lockService = new BookingLockService(redisTemplateProvider);
        String key = "booking:lock:court:1:2026-12-10:09:00";

        Optional<String> token = lockService.tryLock(key, Duration.ofSeconds(10));
        assertTrue(token.isPresent());
        lockService.unlock(key, "not-the-owner");

        assertTrue(lockService.tryLock(key, Duration.ofSeconds(10)).isEmpty());
    }
}
