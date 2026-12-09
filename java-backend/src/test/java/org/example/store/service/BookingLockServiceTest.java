package org.example.store.service;

import org.example.store.exception.DuplicateResourceException;
import org.example.store.mapper.BookingMapper;
import org.example.store.model.dto.BookingCreateRequest;
import org.example.store.model.dto.BookingDTO;
import org.example.store.model.entity.Booking;
import org.example.store.model.entity.BookingStatus;
import org.example.store.model.entity.Court;
import org.example.store.repository.BookingRepo;
import org.example.store.repository.CourtRepo;
import org.example.store.repository.CustomerRepo;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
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

    @Test
    void concurrentCreate_thirtyThreadsSameSlot_onlyOneSucceedsZeroOversell() throws InterruptedException {
        when(redisTemplateProvider.getIfAvailable()).thenReturn(null);
        BookingLockService lockService = new BookingLockService(redisTemplateProvider);

        BookingRepo bookingRepo = mock(BookingRepo.class);
        CourtRepo courtRepo = mock(CourtRepo.class);
        CustomerRepo customerRepo = mock(CustomerRepo.class);
        BookingMapper bookingMapper = mock(BookingMapper.class);

        Court court = new Court();
        court.setId(1L);
        court.setName("羽毛球馆 1 号场");
        court.setCapacity(1);
        LocalDate date = LocalDate.of(2026, 12, 10);
        LocalTime start = LocalTime.of(9, 0);
        LocalTime end = LocalTime.of(10, 0);

        CopyOnWriteArrayList<Booking> persisted = new CopyOnWriteArrayList<>();
        when(courtRepo.findById(1L)).thenReturn(Optional.of(court));
        when(customerRepo.existsById(any())).thenReturn(true);
        when(bookingRepo.findByCourtIdAndBookingDateAndStartTime(1L, date, start))
                .thenAnswer(inv -> List.copyOf(persisted));
        when(bookingMapper.toEntity(any(BookingCreateRequest.class))).thenAnswer(inv -> {
            Booking b = new Booking();
            b.setCourt(court);
            b.setBookingDate(date);
            b.setStartTime(start);
            b.setEndTime(end);
            b.setStatus(BookingStatus.BOOKED);
            return b;
        });
        when(bookingRepo.save(any(Booking.class))).thenAnswer(inv -> {
            Booking b = inv.getArgument(0);
            persisted.add(b);
            return b;
        });
        when(bookingMapper.toDTO(any(Booking.class)))
                .thenReturn(BookingDTO.builder().id(1L).status(BookingStatus.BOOKED).build());

        BookingService bookingService = new BookingService(bookingRepo, courtRepo, customerRepo, bookingMapper,
                lockService);

        int threads = 30;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch ready = new CountDownLatch(threads);
        CountDownLatch startGun = new CountDownLatch(1);
        CountDownLatch done = new CountDownLatch(threads);
        AtomicInteger successCount = new AtomicInteger();
        AtomicInteger rejectedCount = new AtomicInteger();

        for (int i = 0; i < threads; i++) {
            final long customerId = i + 1L;
            pool.submit(() -> {
                ready.countDown();
                try {
                    startGun.await();
                    BookingCreateRequest req = BookingCreateRequest.builder().courtId(1L).customerId(customerId)
                            .bookingDate(date).startTime(start).endTime(end).build();
                    bookingService.create(req);
                    successCount.incrementAndGet();
                } catch (DuplicateResourceException expected) {
                    rejectedCount.incrementAndGet();
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                } finally {
                    done.countDown();
                }
            });
        }

        assertTrue(ready.await(5, TimeUnit.SECONDS));
        startGun.countDown();
        assertTrue(done.await(10, TimeUnit.SECONDS));
        pool.shutdownNow();

        assertEquals(1, successCount.get(), "Exactly one concurrent request should succeed");
        assertEquals(threads - 1, rejectedCount.get(), "All other concurrent requests must be rejected");
        assertEquals(1, persisted.size(), "Zero overselling allowed in persisted bookings");
    }
}
